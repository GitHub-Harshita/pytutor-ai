"""Natural voice for Ms. Aanya: POST text, get back a WAV file."""

from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.rate_limit import RateLimiter
from app.deps import current_user
from app.models import User
from app.services import tts

router = APIRouter(prefix="/api/tts", tags=["voice"])


class TTSIn(BaseModel):
    text: str = Field(min_length=1)
    voice: str | None = Field(default=None, max_length=40)


class VoiceOut(BaseModel):
    name: str
    character: str


class WarmOut(BaseModel):
    done: int
    total: int
    state: str


class TTSStatusOut(BaseModel):
    available: bool
    model: str | None
    default_voice: str
    voices: list[VoiceOut]
    lessons_ready: WarmOut


@lru_cache
def _limiter() -> RateLimiter:
    return RateLimiter(get_settings().tts_rate_limit_per_minute)


@router.get("/status", response_model=TTSStatusOut)
def status():
    """Lets the frontend decide between the natural voice and the browser voice."""
    ok = tts.available()
    return TTSStatusOut(
        available=ok,
        model=get_settings().tts_model if ok else None,
        default_voice=tts.default_voice(),
        voices=[VoiceOut(name=n, character=c) for n, c in tts.VOICES.items()],
        lessons_ready=WarmOut(**tts.warm_progress),
    )


@router.post("", responses={200: {"content": {"audio/wav": {}}}})
async def speak(body: TTSIn, user: User = Depends(current_user)):
    text = " ".join(body.text.split())
    if len(text) > get_settings().tts_max_chars:
        raise HTTPException(413, f"Text too long for one clip (max {get_settings().tts_max_chars} characters).")
    _limiter().check(f"tts:{user.id}")
    try:
        audio = await tts.synthesize(text, body.voice)
    except tts.TTSUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except tts.TTSError as e:
        tts.log.warning("tts failed", extra={"fields": {"error": str(e)}})
        raise HTTPException(e.status, "Natural voice is busy right now; using the browser voice.") from e
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "private, max-age=86400"})
