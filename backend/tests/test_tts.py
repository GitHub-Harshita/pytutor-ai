import io
import wave

from app.services import tts


def test_status_without_key_uses_browser_voice(client):
    r = client.get("/api/tts/status")
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is False
    assert body["default_voice"] in {v["name"] for v in body["voices"]}


def test_speak_needs_login_and_key(client, auth):
    assert client.post("/api/tts", json={"text": "Hi"}).status_code == 401
    assert client.post("/api/tts", json={"text": "Hi"}, headers=auth).status_code == 503


def test_speak_returns_wav_and_caches(client, auth, monkeypatch):
    calls = []

    async def fake(text, voice):
        calls.append((text, voice))
        return tts._as_wav(b"\x00\x01" * 2400, "audio/L16;codec=pcm;rate=24000")  # raw PCM from older models

    monkeypatch.setattr(tts, "available", lambda: True)
    monkeypatch.setattr(tts, "_call_gemini", fake)
    tts.clear_cache()

    for _ in range(2):
        r = client.post("/api/tts", json={"text": "Namaste!  Aaj hum loops seekhenge.", "voice": "Kore"}, headers=auth)
        assert r.status_code == 200
        assert r.headers["content-type"] == "audio/wav"
        with wave.open(io.BytesIO(r.content)) as w:
            assert (w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()) == (24000, 1, 2, 2400)
    assert calls == [("Namaste! Aaj hum loops seekhenge.", "Kore")]  # whitespace normalised, second hit cached

    client.post("/api/tts", json={"text": "Hello", "voice": "NotAVoice"}, headers=auth)
    assert calls[-1] == ("Hello", tts.default_voice())  # unknown voices fall back to the default


def test_speak_errors_map_to_fallback_statuses(client, auth, monkeypatch):
    async def busy(text, voice):
        raise tts.TTSError("quota", 429)

    monkeypatch.setattr(tts, "available", lambda: True)
    monkeypatch.setattr(tts, "_call_gemini", busy)
    tts.clear_cache()
    assert client.post("/api/tts", json={"text": "Quota test"}, headers=auth).status_code == 429
    assert client.post("/api/tts", json={"text": "x" * 5000}, headers=auth).status_code == 413


def test_wav_passthrough():
    wav = tts._pcm_to_wav(b"\x00\x00" * 10)
    assert tts._as_wav(wav, "audio/wav") is wav
