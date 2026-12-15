
"""
Lightweight transcribe-only endpoint.

Used for short replies such as yes/no confirmations.
Requires owner authentication.
"""

import sys
import tempfile
import os
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3]))

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException

from app.core.security import get_current_owner
from nlp.asr.asr_client import transcribe


router = APIRouter(
    prefix="/voice",
    tags=["Voice Audio Intake"],
)


@router.post("/transcribe-only")
async def transcribe_only(
    file: UploadFile = File(...),
    owner: dict = Depends(get_current_owner),
):
    suffix = os.path.splitext(file.filename or "")[1] or ".wav"
    tmp_path = None

    try:
        contents = await file.read()

        if not contents:
            raise HTTPException(
                status_code=400,
                detail="Uploaded audio file is empty.",
            )

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix,
        ) as tmp:
            tmp.write(contents)
            tmp_path = tmp.name

        transcript = transcribe(tmp_path)

        return {
            "status": "success",
            "transcript": transcript,
        }

    except HTTPException:
        raise

    except Exception as e:
        print(f"[voice-transcribe] Transcription failed: {e}")
        raise HTTPException(
            status_code=500,
            detail="Audio transcription failed.",
        )

    finally:
        await file.close()

        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
