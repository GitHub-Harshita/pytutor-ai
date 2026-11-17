"""Deterministic offline provider: lets tests, CI and evals run without an API key."""

import asyncio
import hashlib
import json
import re
from collections.abc import AsyncIterator

from pydantic import BaseModel

from app.llm.base import EmbedTask, LLMProvider, Message, normalize

_WORD = re.compile(r"[a-z_]+")


class MockProvider(LLMProvider):
    name = "mock"
    chat_model = fast_model = "mock-1"
    supports_embeddings = True

    def __init__(self, embed_dim: int = 768):
        self.embed_dim = embed_dim
        self.json_responses: dict[str, str] = {}  # tests can inject canned JSON per schema name

    async def stream_chat(self, system: str, messages: list[Message], *, temperature: float = 0.4) -> AsyncIterator[str]:
        question = messages[-1].content if messages else ""
        has_context = "<context>" in system
        answer = (
            f'Great question! You asked: "{question[:120]}". '
            + ("Based on the lesson notes [1], here is the idea step by step. " if has_context else "")
            + "Try it in the compiler and tell me what you see!"
        )
        for word in answer.split(" "):
            await asyncio.sleep(0)
            yield word + " "

    async def _complete(self, system: str, prompt: str, *, schema: type[BaseModel] | None, fast: bool) -> str:
        if schema is not None and schema.__name__ in self.json_responses:
            return self.json_responses[schema.__name__]
        return json.dumps({"text": "mock"})

    async def embed(self, texts: list[str], task: EmbedTask) -> list[list[float]]:
        # Hashed bag-of-words: crude, but similar texts really do get similar vectors.
        out = []
        for t in texts:
            vec = [0.0] * self.embed_dim
            for w in _WORD.findall(t.lower()):
                h = int(hashlib.md5(w.encode()).hexdigest(), 16)
                vec[h % self.embed_dim] += 1.0
            out.append(normalize(vec))
        return out
