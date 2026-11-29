"""Voice clips are saved on disk and the lessons' voice is pre-generated in the background."""

import asyncio

import pytest

from app.services import tts


@pytest.fixture
def fake_voice(monkeypatch, tmp_path):
    calls = []

    async def fake(text, voice):
        calls.append(text)
        return tts._pcm_to_wav(b"\x00\x00" * 240)

    monkeypatch.setattr(tts, "available", lambda: True)
    monkeypatch.setattr(tts, "_call_gemini", fake)
    monkeypatch.setattr(tts, "cache_dir", lambda: tmp_path)
    tts.clear_cache()
    yield calls
    tts.clear_cache()


def test_clips_survive_a_restart(fake_voice, tmp_path):
    first = asyncio.run(tts.synthesize("Namaste! Loops repeat work."))
    assert len(list(tmp_path.glob("*.wav"))) == 1
    tts.clear_cache()  # memory gone, like after a restart
    again = asyncio.run(tts.synthesize("Namaste! Loops repeat work."))
    assert again == first and fake_voice == ["Namaste! Loops repeat work."]
    assert tts.is_cached("Namaste! Loops repeat work.")


def test_warmup_generates_each_lesson_clip_once(fake_voice, monkeypatch):
    monkeypatch.setattr(tts, "lesson_phrases", lambda: ["Short one.", "Loops repeat work. They save time."])
    monkeypatch.setattr(tts.get_settings(), "tts_warmup_interval", 0)
    asyncio.run(tts.synthesize("Short one."))  # already heard by a student
    asyncio.run(tts.warm_lessons())
    assert fake_voice == ["Short one.", "Loops repeat work. They save time."]
    assert tts.warm_progress == {"done": 2, "total": 2, "state": "done"}


def test_warmup_backs_off_on_quota(fake_voice, monkeypatch):
    monkeypatch.setattr(tts, "lesson_phrases", lambda: ["One.", "Two."])
    monkeypatch.setattr(tts.get_settings(), "tts_warmup_interval", 0)
    waits = []
    real_sleep = asyncio.sleep

    async def no_wait(seconds):
        waits.append(seconds)
        await real_sleep(0)

    monkeypatch.setattr(tts.asyncio, "sleep", no_wait)
    failures = iter([tts.TTSError("quota", 429)])

    async def flaky(text, voice):
        if text == "Two.":
            err = next(failures, None)
            if err:
                raise err
        return tts._pcm_to_wav(b"\x00\x00" * 10)

    monkeypatch.setattr(tts, "_call_gemini", flaky)
    asyncio.run(tts.warm_lessons())
    assert 900 in waits  # paused 15 minutes after a quota error, then finished
    assert tts.warm_progress["state"] == "done" and tts.warm_progress["done"] == 2


def test_status_reports_lesson_progress(client):
    body = client.get("/api/tts/status").json()
    assert set(body["lessons_ready"]) == {"done", "total", "state"}
