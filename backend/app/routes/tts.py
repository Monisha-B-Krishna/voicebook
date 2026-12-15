
"""
General-purpose TTS endpoint.

Converts text to spoken Kannada audio.
Requires owner authentication because it may process
private booking, payment and return information.
"""

import sys
import base64
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3]))

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.security import get_current_owner
from nlp.tts.tts_client import synthesize_audio_bytes


router = APIRouter(
    prefix="/tts",
    tags=["Text to Speech"],
)


class SynthesizeRequest(BaseModel):
    text: str
    language_code: str = "kn-IN"


@router.post("/synthesize")
def synthesize(
    request: SynthesizeRequest,
    owner: dict = Depends(get_current_owner),
):
    try:
        audio_bytes = synthesize_audio_bytes(
            request.text,
            request.language_code,
        )

        audio_base64 = base64.b64encode(
            audio_bytes
        ).decode("utf-8")

        return {
            "status": "success",
            "audio_base64": audio_base64,
        }

    except Exception as e:
        print(f"[tts] Synthesis failed: {e}")

        return {
            "status": "error",
            "message": "Text-to-speech generation failed.",
        }
