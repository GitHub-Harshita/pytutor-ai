"""The Gemini provider retries busy models and falls back to lighter ones (no network)."""

import asyncio

import pytest
from google.genai import errors as genai_errors

from app.llm import gemini
from app.llm.base import LLMError, Message


def busy(code=503):
    return genai_errors.ServerError(code, {"error": {"code": code, "message": "high demand", "status": "UNAVAILABLE"}})


class Chunk:
    def __init__(self, text):
        self.text = text


HANG = object()  # a model that never answers
STALL = object()  # starts answering, then goes quiet


class FakeModels:
    def __init__(self, script):
        self.script = script  # model -> list of outcomes (exception or text), consumed in order
        self.calls = []

    def _next(self, model):
        self.calls.append(model)
        outcome = self.script[model].pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def generate_content_stream(self, model, contents, config):
        text = self._next(model)

        async def gen():
            if text is HANG:
                await asyncio.sleep(30)
            if text is STALL:
                yield Chunk("Loops ")
                await asyncio.sleep(30)
            for word in text.split():
                yield Chunk(word + " ")

        return gen()

    async def generate_content(self, model, contents, config):
        text = self._next(model)
        if text is HANG:
            await asyncio.sleep(30)
        return type("R", (), {"text": text})()


def provider(script, fallbacks=None):
    p = gemini.GeminiProvider("key", "main", "fast", "embed", 768, fallbacks)
    fake = FakeModels(script)
    p.client = type("C", (), {"aio": type("A", (), {"models": fake})()})()
    return p, fake


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(gemini, "RETRY_DELAY_SECONDS", 0)
    for name in ("FIRST_TOKEN_TIMEOUT", "CHUNK_TIMEOUT", "COMPLETE_TIMEOUT"):
        monkeypatch.setattr(gemini, name, 0.05)
    gemini.GeminiProvider._cooldown.clear()
    real = asyncio.sleep
    monkeypatch.setattr(gemini.asyncio, "sleep", lambda s: real(0) if s < 5 else real(s))


async def collect(p):
    return "".join([t async for t in p.stream_chat("sys", [Message("user", "hi")])])


def test_busy_model_is_retried_then_falls_back():
    p, fake = provider({"main": [busy(), busy()], "missing": [busy(404)], "fast": ["hello there"]}, ["missing"])
    assert asyncio.run(collect(p)) == "hello there "
    assert fake.calls == ["main", "main", "missing", "fast"]


def test_retry_succeeds_on_same_model():
    p, fake = provider({"main": [busy(), "ok"], "fast": []})
    assert asyncio.run(collect(p)) == "ok "
    assert fake.calls == ["main", "main"]


def test_bad_key_is_not_retried():
    bad = genai_errors.ClientError(400, {"error": {"code": 400, "message": "API key not valid", "status": "INVALID_ARGUMENT"}})
    p, fake = provider({"main": [bad], "fast": ["never"]})
    with pytest.raises(LLMError, match="400"):
        asyncio.run(collect(p))
    assert fake.calls == ["main"]


def test_all_busy_raises_friendly_error():
    p, _ = provider({"main": [busy(), busy()], "fast": [busy(429)]})
    with pytest.raises(LLMError, match="all models busy"):
        asyncio.run(collect(p))


def test_quiz_calls_fall_back_too():
    p, fake = provider({"fast": [busy(), busy()], "main": ["{}"]})
    assert asyncio.run(p._complete("sys", "q", schema=None, fast=True)) == "{}"
    assert fake.calls == ["fast", "fast", "main"]


def test_stuck_model_times_out_and_rests_for_the_next_student():
    p, fake = provider({"main": [HANG], "fast": ["hi there", "second answer"]})
    assert asyncio.run(collect(p)) == "hi there "
    assert fake.calls == ["main", "fast"]  # the stuck model isn't tried twice
    # next request skips the resting model entirely: no waiting
    assert asyncio.run(collect(p)) == "second answer "
    assert fake.calls == ["main", "fast", "fast"]


def test_model_that_stops_mid_answer_reports_an_error():
    p, _ = provider({"main": [STALL], "fast": ["never"]})
    with pytest.raises(LLMError, match="mid-answer"):
        asyncio.run(collect(p))


def test_quiz_call_times_out_to_the_next_model():
    p, fake = provider({"fast": [HANG], "main": ["{}"]})
    assert asyncio.run(p._complete("sys", "q", schema=None, fast=True)) == "{}"
    assert fake.calls == ["fast", "main"]


def test_resting_model_comes_back_after_cooldown(monkeypatch):
    p, fake = provider({"main": [HANG, "back again"], "fast": ["fallback"]})
    asyncio.run(collect(p))
    gemini.GeminiProvider._cooldown["main"] = 0  # cooldown over
    assert asyncio.run(collect(p)) == "back again "
