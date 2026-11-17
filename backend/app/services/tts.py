"""Natural-sounding voice for Ms. Aanya, using Gemini's neural text-to-speech.

The browser's built-in voices (Web Speech API) sound robotic, so the frontend asks this
service for audio first and only falls back to the browser voice when it is unavailable.

- Returns a WAV file (24 kHz, 16-bit mono PCM).
- Results are cached in memory, so repeated lines (the welcome greeting, "Repeat", lesson
  intros heard by many students) don't spend the free-tier quota again.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import re
import wave
from collections import OrderedDict

from app.core.config import get_settings

log = logging.getLogger("app.tts")

# Gemini prebuilt female voices that suit a warm teacher (name -> character, from Google's voice list).
VOICES: dict[str, str] = {
    "Sulafat": "Warm",
    "Vindemiatrix": "Gentle",
    "Achernar": "Soft",
    "Despina": "Smooth",
    "Aoede": "Breezy",
    "Kore": "Firm",
    "Leda": "Youthful",
}


class TTSUnavailable(Exception):
    """Natural voice isn't configured (no Gemini key / disabled). Frontend uses the browser voice."""


class TTSError(Exception):
    """The TTS call failed (quota, network...). Frontend falls back for this line."""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def available() -> bool:
    s = get_settings()
    if s.tts_provider == "off":
        return False
    return bool(s.gemini_api_key)


def default_voice() -> str:
    v = get_settings().tts_voice
    return v if v in VOICES else "Sulafat"


# ---------- small in-memory LRU cache ----------
_cache: OrderedDict[str, bytes] = OrderedDict()
_cache_bytes = 0
_lock = asyncio.Lock()
_inflight: dict[str, asyncio.Future[bytes]] = {}


def _key(text: str, voice: str) -> str:
    s = get_settings()
    return hashlib.sha256(f"{s.tts_model}|{voice}|{s.tts_style}|{s.tts_language}|{text}".encode()).hexdigest()


def _cache_put(key: str, data: bytes) -> None:
    global _cache_bytes
    limit = get_settings().tts_cache_mb * 1024 * 1024
    _cache[key] = data
    _cache_bytes += len(data)
    while _cache_bytes > limit and _cache:
        _, old = _cache.popitem(last=False)
        _cache_bytes -= len(old)


def clear_cache() -> None:
    global _cache_bytes
    _cache.clear()
    _cache_bytes = 0


# ---------- audio helpers ----------
def _pcm_to_wav(pcm: bytes, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def _as_wav(data: bytes, mime: str | None) -> bytes:
    if data[:4] == b"RIFF":  # gemini-3.8 TTS returns WAV by default
        return data
    m = re.search(r"rate=(\d+)", mime or "")  # older models: raw audio/L16;rate=24000
    return _pcm_to_wav(data, int(m.group(1)) if m else 24000)


# ---------- synthesis ----------
_client = None


def _gemini():
    global _client
    if _client is None:
        from google import genai

        _client = genai.Client(api_key=get_settings().gemini_api_key)
    return _client


async def _call_gemini(text: str, voice: str) -> bytes:
    from google.genai import errors as genai_errors
    from google.genai import types

    s = get_settings()
    speech = types.SpeechConfig(
        voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)),
        language_code=s.tts_language or None,
    )
    config = types.GenerateContentConfig(response_modalities=["AUDIO"], speech_config=speech)

    async def attempt(with_style: bool, model: str | None = None):
        part = types.Part(text=text)
        if with_style and s.tts_style:
            # 3.8 TTS reads the text verbatim; *how* to say it goes in speech_metadata.
            part.speech_metadata = types.SpeechMetadata(style=s.tts_style)
        return await asyncio.wait_for(
            _gemini().aio.models.generate_content(
                model=model or s.tts_model, contents=[types.Content(role="user", parts=[part])], config=config
            ),
            timeout=s.tts_timeout_seconds,
        )

    try:
        try:
            resp = await attempt(with_style=True)
        except genai_errors.ClientError as e:
            if e.code == 429 and s.tts_fallback_model:
                resp = await attempt(with_style=True, model=s.tts_fallback_model)
            elif e.code == 400:
                # a model that doesn't know speech_metadata: retry with plain text
                resp = await attempt(with_style=False)
            else:
                raise
        except genai_errors.ServerError as e:
            if e.code not in (500, 503, 504) or not s.tts_fallback_model:
                raise
            # main voice model overloaded ("high demand"): the lite voice model is usually free
            log.warning("tts model busy, using fallback", extra={"fields": {"code": e.code}})
            resp = await attempt(with_style=True, model=s.tts_fallback_model)
    except genai_errors.APIError as e:
        status = 429 if e.code == 429 else 502
        raise TTSError(f"Gemini TTS error {e.code}: {e.message}", status) from e
    except TimeoutError as e:
        raise TTSError("Gemini TTS timed out", 504) from e
    except Exception as e:  # network / proxy errors
        raise TTSError(f"Gemini TTS failed: {type(e).__name__}: {e}") from e

    for cand in resp.candidates or []:
        for part in (cand.content.parts if cand.content else None) or []:
            if part.inline_data and part.inline_data.data:
                return _as_wav(part.inline_data.data, part.inline_data.mime_type)
    raise TTSError("Gemini TTS returned no audio")


async def synthesize(text: str, voice: str | None = None) -> bytes:
    """Speak `text` in a natural voice; returns WAV bytes. Raises TTSUnavailable / TTSError."""
    if not available():
        raise TTSUnavailable("Natural voice needs GEMINI_API_KEY on the server.")
    voice = voice if voice in VOICES else default_voice()
    key = _key(text, voice)

    async with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
        fut = _inflight.get(key)
        owner = fut is None
        if owner:
            fut = asyncio.get_running_loop().create_future()
            _inflight[key] = fut
    if not owner:
        return await asyncio.shield(fut)  # same line requested twice at once: share one call

    try:
        data = await _call_gemini(text, voice)
    except Exception as e:
        fut.set_exception(e)
        fut.exception()  # mark retrieved so asyncio doesn't warn when nobody else waited
        raise
    finally:
        async with _lock:
            _inflight.pop(key, None)
    async with _lock:
        _cache_put(key, data)
    fut.set_result(data)
    return data
