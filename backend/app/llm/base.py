"""Provider-agnostic LLM interface.

Every feature (tutor chat, quiz generation, code review, RAG embeddings) talks to this
interface only, so switching Gemini -> Groq -> OpenAI is a one-line .env change.
"""

import json
import logging
import re
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal, TypeVar

from pydantic import BaseModel, ValidationError

log = logging.getLogger("app.llm")

T = TypeVar("T", bound=BaseModel)
Role = Literal["user", "assistant"]
EmbedTask = Literal["document", "query"]


@dataclass
class Message:
    role: Role
    content: str


class LLMError(RuntimeError):
    """Raised when the provider fails or returns something unusable."""


class LLMProvider(ABC):
    name: str = "base"
    chat_model: str = ""
    fast_model: str = ""
    supports_embeddings: bool = False

    @abstractmethod
    def stream_chat(self, system: str, messages: list[Message], *, temperature: float = 0.4) -> AsyncIterator[str]:
        """Yield the answer text chunk by chunk."""

    @abstractmethod
    async def _complete(self, system: str, prompt: str, *, schema: type[BaseModel] | None, fast: bool) -> str:
        """Return the raw completion text (JSON text when `schema` is given)."""

    async def embed(self, texts: list[str], task: EmbedTask) -> list[list[float]]:
        raise LLMError(f"{self.name} does not support embeddings")

    async def complete_json(self, system: str, prompt: str, schema: type[T], *, fast: bool = True, retries: int = 1) -> T:
        """Structured output: ask for JSON, validate with Pydantic, retry once with the error.

        This validate-and-repair loop is what makes LLM output safe to use as data.
        """
        last_error = ""
        for attempt in range(retries + 1):
            p = (
                prompt
                if not last_error
                else f"{prompt}\n\nYour previous reply was invalid: {last_error}\nReturn ONLY valid JSON."
            )
            started = time.perf_counter()
            raw = await self._complete(system, p, schema=schema, fast=fast)
            log.info(
                "llm.complete_json",
                extra={
                    "fields": {
                        "provider": self.name,
                        "schema": schema.__name__,
                        "attempt": attempt,
                        "latency_ms": int((time.perf_counter() - started) * 1000),
                    }
                },
            )
            try:
                return schema.model_validate(json.loads(strip_dashes(extract_json(raw))))
            except (json.JSONDecodeError, ValidationError) as e:
                last_error = str(e)[:400]
        raise LLMError(f"Model returned invalid {schema.__name__}: {last_error}")


# Models love long dashes; the app's house style doesn't use them (written as escapes on purpose).
_DASH = re.compile(r"[ \t]*[\u2014\u2013\u2015][ \t]*")
_RANGE = re.compile(r"(?<=\d)[\u2013\u2014](?=\d)")


def strip_dashes(text: str) -> str:
    """Replace em/en dashes: "1\u20135" -> "1-5", "word \u2014 word" -> "word, word"."""
    return _DASH.sub(", ", _RANGE.sub("-", text))


# the end of a chunk that a later chunk could still change: "... 2", "word \u2014", "1\u2013"
_UNSETTLED = re.compile(r"[\d \t\u2014\u2013\u2015]*$")


class DashFilter:
    """strip_dashes for a token stream, where a dash and its neighbours can arrive in different chunks."""

    def __init__(self) -> None:
        self._held = ""  # raw text not sent yet

    def feed(self, piece: str) -> str:
        buf = self._held + piece
        cut = _UNSETTLED.search(buf).start()
        self._held = buf[cut:]
        return strip_dashes(buf[:cut])

    def flush(self) -> str:
        held, self._held = self._held, ""
        return strip_dashes(held)


def extract_json(text: str) -> str:
    """Models sometimes wrap JSON in ```json fences or add a sentence: strip that."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
    if start > 0:
        text = text[start:]
    return text


def normalize(vec: list[float]) -> list[float]:
    """Unit-length vectors make cosine similarity == dot product (and are required for
    reduced-dimension Gemini embeddings)."""
    norm = sum(x * x for x in vec) ** 0.5 or 1.0
    return [x / norm for x in vec]
