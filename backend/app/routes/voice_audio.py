
"""
Audio intake endpoint for the mobile app.

Accepts recorded audio, runs ASR + NLU, and returns the parsed
result for owner review. Does not save business transactions.
"""

import sys
import tempfile
import os
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3]))

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Query,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.core.security import get_current_owner
from app.database.connection import get_db
from app.models.database_models import Inventory

from nlp.asr.asr_client import transcribe
from nlp.nlu.nlu_client import parse_utterance
from app.services.minio_client import archive_bronze, archive_silver


router = APIRouter(
    prefix="/voice",
    tags=["Voice Audio Intake"],
)


@router.post("/process-audio")
async def process_audio(
    file: UploadFile = File(...),
    backend: str = Query(
        default="groq",
        description="NLU backend: claude, groq, or ollama",
    ),
    db: Session = Depends(get_db),
    owner: dict = Depends(get_current_owner),
):
    """
    Transcribes uploaded audio and extracts structured intent/entities.

    Returns the parsed result for owner review.
    Does not save business transactions.
    """

    suffix = os.path.splitext(file.filename or "audio.wav")[1] or ".wav"

    tmp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix,
        ) as tmp:
            contents = await file.read()
            tmp.write(contents)
            tmp_path = tmp.name

        if not contents:
            raise HTTPException(
                status_code=400,
                detail="Uploaded audio file is empty.",
            )

        file_size = len(contents)

        print(
            f"[voice/process-audio] Received file: "
            f"{file.filename}, size: {file_size} bytes"
        )

        transcript = transcribe(tmp_path)

        print(
            f"[voice/process-audio] ASR transcript: {transcript!r}"
        )

        catalogue = [
            {
                "inventory_code": item.inventory_code,
                "item_name": item.item_name,
                "item_name_kn": item.item_name_kn,
                "category": item.category,
                "unit": item.unit,
                "is_service": item.is_service,
            }
            for item in (
                db.query(Inventory)
                .filter(Inventory.is_active.is_(True))
                .order_by(Inventory.item_id)
                .all()
            )
        ]

        result = parse_utterance(
            transcript,
            backend=backend,
            catalogue=catalogue,
        )

        print(
            f"[voice/process-audio] Parsed "
            f"{len(result.transactions)} transaction(s)"
        )

        try:
            archive_bronze(contents, transcript)
            archive_silver(result.model_dump())
        except Exception as archive_err:
            print(
                "[voice/process-audio] "
                f"MinIO archiving failed (non-fatal): {archive_err}"
            )

        return {
            "status": "success",
            "result": result.model_dump(),
        }

    except HTTPException:
        raise

    except Exception as e:
        print(f"[voice/process-audio] ERROR: {e}")
        raise HTTPException(
            status_code=500,
            detail="Audio processing failed.",
        )

    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)

        await file.close()
