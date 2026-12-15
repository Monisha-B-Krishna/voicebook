
import os
import json
import io
import time
import uuid
from pathlib import Path
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from minio import Minio


# Storage configuration
STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "minio").lower()

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin123")

PLAYBACK_MINIO_ENDPOINT = os.getenv(
    "PLAYBACK_MINIO_ENDPOINT",
    "localhost:9000",
)

R2_ENDPOINT = os.getenv("R2_ENDPOINT", "")
R2_ACCESS_KEY = os.getenv("R2_ACCESS_KEY", "")
R2_SECRET_KEY = os.getenv("R2_SECRET_KEY", "")

SUPABASE_S3_ENDPOINT = os.getenv("SUPABASE_S3_ENDPOINT", "")
SUPABASE_S3_ACCESS_KEY = os.getenv("SUPABASE_S3_ACCESS_KEY", "")
SUPABASE_S3_SECRET_KEY = os.getenv("SUPABASE_S3_SECRET_KEY", "")
SUPABASE_S3_REGION = os.getenv("SUPABASE_S3_REGION", "")

BRONZE_BUCKET = "voicebook-bronze"
SILVER_BUCKET = "voicebook-silver"
GOLD_BUCKET = "voicebook-gold"

AUDIO_RETENTION_DAYS = 20

_client = None
_playback_client = None


class SupabaseS3Response:
    def __init__(self, body):
        self.body = body

    def read(self, *args, **kwargs):
        return self.body.read(*args, **kwargs)

    def close(self):
        self.body.close()

    def release_conn(self):
        self.body.close()


class SupabaseS3Client:
    """Adapter exposing the MinIO-style methods used by VoiceBook."""

    def __init__(self):
        self.client = boto3.client(
            "s3",
            endpoint_url=SUPABASE_S3_ENDPOINT,
            aws_access_key_id=SUPABASE_S3_ACCESS_KEY,
            aws_secret_access_key=SUPABASE_S3_SECRET_KEY,
            region_name=SUPABASE_S3_REGION,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
            ),
        )

    def bucket_exists(self, bucket):
        try:
            self.client.head_bucket(Bucket=bucket)
            return True
        except ClientError as exc:
            status = exc.response.get("ResponseMetadata", {}).get(
                "HTTPStatusCode"
            )
            if status == 404:
                return False
            raise

    def make_bucket(self, bucket):
        return self.client.create_bucket(Bucket=bucket)

    def put_object(
        self,
        bucket,
        object_name,
        data,
        length,
        content_type="application/octet-stream",
    ):
        return self.client.put_object(
            Bucket=bucket,
            Key=object_name,
            Body=data,
            ContentLength=length,
            ContentType=content_type,
        )

    def get_object(self, bucket, object_name):
        response = self.client.get_object(
            Bucket=bucket,
            Key=object_name,
        )
        return SupabaseS3Response(response["Body"])

    def list_objects(self, bucket, prefix="", recursive=True):
        paginator = self.client.get_paginator("list_objects_v2")

        for page in paginator.paginate(
            Bucket=bucket,
            Prefix=prefix,
        ):
            for item in page.get("Contents", []):
                yield SimpleNamespace(
                    object_name=item["Key"],
                    last_modified=item.get("LastModified"),
                )

    def presigned_get_object(self, bucket, object_name, expires):
        return self.client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": bucket,
                "Key": object_name,
            },
            ExpiresIn=int(expires.total_seconds()),
        )

    def remove_object(self, bucket, object_name):
        return self.client.delete_object(
            Bucket=bucket,
            Key=object_name,
        )


def _create_storage_client(endpoint, access_key, secret_key, secure):
    return Minio(
        endpoint,
        access_key=access_key,
        secret_key=secret_key,
        secure=secure,
    )


def get_client():
    global _client

    if _client is None:
        if STORAGE_BACKEND == "supabase":
            required = (
                SUPABASE_S3_ENDPOINT,
                SUPABASE_S3_ACCESS_KEY,
                SUPABASE_S3_SECRET_KEY,
                SUPABASE_S3_REGION,
            )

            if not all(required):
                raise ValueError(
                    "Supabase S3 environment variables are missing"
                )

            _client = SupabaseS3Client()

        elif STORAGE_BACKEND == "r2":
            if not all((R2_ENDPOINT, R2_ACCESS_KEY, R2_SECRET_KEY)):
                raise ValueError(
                    "Cloudflare R2 environment variables are missing"
                )

            _client = _create_storage_client(
                R2_ENDPOINT,
                R2_ACCESS_KEY,
                R2_SECRET_KEY,
                True,
            )

        elif STORAGE_BACKEND == "minio":
            _client = _create_storage_client(
                MINIO_ENDPOINT,
                MINIO_ACCESS_KEY,
                MINIO_SECRET_KEY,
                False,
            )

        else:
            raise ValueError(
                f"Unsupported storage backend: {STORAGE_BACKEND}"
            )

        _ensure_buckets_exist(_client)

    return _client


def get_playback_client():
    global _playback_client

    if _playback_client is None:
        if STORAGE_BACKEND in ("r2", "supabase"):
            _playback_client = get_client()
        else:
            _playback_client = _create_storage_client(
                PLAYBACK_MINIO_ENDPOINT,
                MINIO_ACCESS_KEY,
                MINIO_SECRET_KEY,
                False,
            )

    return _playback_client


def _ensure_buckets_exist(client):
    for bucket in (BRONZE_BUCKET, SILVER_BUCKET, GOLD_BUCKET):
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)


def _timestamped_key(prefix: str, extension: str) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y/%m/%d/%H%M%S_%f")
    return f"{prefix}/{timestamp}.{extension}"


def _put_json(bucket: str, key: str, payload: dict):
    client = get_client()

    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")

    client.put_object(
        bucket,
        key,
        io.BytesIO(encoded),
        length=len(encoded),
        content_type="application/json",
    )


def _read_json(bucket: str, key: str) -> dict:
    response = get_client().get_object(bucket, key)

    try:
        return json.loads(response.read().decode("utf-8"))
    finally:
        response.close()
        release = getattr(response, "release_conn", None)
        if release:
            release()


def archive_bronze(audio_bytes: bytes, asr_transcript: str) -> dict:
    client = get_client()

    audio_key = _timestamped_key("audio", "wav")

    client.put_object(
        BRONZE_BUCKET,
        audio_key,
        io.BytesIO(audio_bytes),
        length=len(audio_bytes),
        content_type="audio/wav",
    )

    transcript_key = _timestamped_key("asr_transcript", "json")

    _put_json(
        BRONZE_BUCKET,
        transcript_key,
        {
            "transcript": asr_transcript,
            "audio_key": audio_key,
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    )

    return {
        "audio_key": audio_key,
        "transcript_key": transcript_key,
    }


def archive_uploaded_audio(
    audio_bytes: bytes,
    filename: str,
    content_type: str,
    transcript: str = None,
    language: str = None,
) -> dict:
    client = get_client()

    archive_id = int(time.time() * 1_000_000)
    safe_filename = Path(filename).name or "audio"
    extension = Path(safe_filename).suffix.lower() or ".audio"

    audio_key = f"uploaded_audio/{archive_id}_{uuid.uuid4().hex}{extension}"

    created_at = datetime.now(timezone.utc)
    expires_at = created_at + timedelta(days=AUDIO_RETENTION_DAYS)

    client.put_object(
        BRONZE_BUCKET,
        audio_key,
        io.BytesIO(audio_bytes),
        length=len(audio_bytes),
        content_type=content_type or "application/octet-stream",
    )

    metadata = {
        "id": archive_id,
        "filename": safe_filename,
        "audio_key": audio_key,
        "content_type": content_type,
        "size": len(audio_bytes),
        "transcript": transcript,
        "language": language,
        "created_at": created_at.isoformat(),
        "expires_at": expires_at.isoformat(),
    }

    _put_json(
        BRONZE_BUCKET,
        f"uploaded_metadata/{archive_id}.json",
        metadata,
    )

    return metadata


def list_uploaded_audio() -> list:
    client = get_client()
    playback_client = get_playback_client()
    results = []

    objects = client.list_objects(
        BRONZE_BUCKET,
        prefix="uploaded_metadata/",
        recursive=True,
    )

    for obj in objects:
        if not obj.object_name.endswith(".json"):
            continue

        try:
            metadata = _read_json(BRONZE_BUCKET, obj.object_name)

            metadata["playback_url"] = playback_client.presigned_get_object(
                BRONZE_BUCKET,
                metadata["audio_key"],
                expires=timedelta(hours=1),
            )

            results.append(metadata)

        except Exception as exc:
            print(f"[Storage] Could not read archive {obj.object_name}: {exc}")

    results.sort(
        key=lambda item: item.get("created_at", ""),
        reverse=True,
    )

    return results


def delete_uploaded_audio(archive_id: int) -> bool:
    client = get_client()
    metadata_key = f"uploaded_metadata/{archive_id}.json"

    try:
        metadata = _read_json(BRONZE_BUCKET, metadata_key)

        client.remove_object(BRONZE_BUCKET, metadata["audio_key"])
        client.remove_object(BRONZE_BUCKET, metadata_key)

        return True

    except Exception as exc:
        print(f"[Storage] Archive deletion failed: {exc}")
        return False


def cleanup_expired_audio() -> int:
    client = get_client()

    cutoff = datetime.now(timezone.utc) - timedelta(
        days=AUDIO_RETENTION_DAYS
    )

    deleted_count = 0

    prefixes = (
        "audio/",
        "asr_transcript/",
        "uploaded_audio/",
        "uploaded_metadata/",
    )

    for prefix in prefixes:
        objects = client.list_objects(
            BRONZE_BUCKET,
            prefix=prefix,
            recursive=True,
        )

        for obj in objects:
            if obj.last_modified and obj.last_modified < cutoff:
                try:
                    client.remove_object(BRONZE_BUCKET, obj.object_name)
                    deleted_count += 1
                except Exception as exc:
                    print(f"[Storage] Cleanup failed: {exc}")

    print(f"[Storage] Cleanup completed. Deleted {deleted_count} objects.")
    return deleted_count


def archive_silver(nlu_result_dict: dict) -> str:
    key = _timestamped_key("nlu_result", "json")
    _put_json(SILVER_BUCKET, key, nlu_result_dict)
    return key


def archive_gold(validated_result_dict: dict) -> str:
    key = _timestamped_key("confirmed_transaction", "json")
    _put_json(GOLD_BUCKET, key, validated_result_dict)
    return key
