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
            for word in text.split():
                yield Chunk(word + " ")

        return gen()

    async def generate_content(self, model, contents, config):
        text = self._next(model)
        return type("R", (), {"text": text})()


def provider(script, fallbacks=None):
    p = gemini.GeminiProvider("key", "main", "fast", "embed", 768, fallbacks)
    fake = FakeModels(script)
    p.client = type("C", (), {"aio": type("A", (), {"models": fake})()})()
    return p, fake


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(gemini, "RETRY_DELAY_SECONDS", 0)
    real = asyncio.sleep
    monkeypatch.setattr(gemini.asyncio, "sleep", lambda s: real(0))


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
