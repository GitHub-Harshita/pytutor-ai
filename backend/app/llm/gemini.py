"""Google Gemini provider (free tier: Flash / Flash-Lite + gemini-embedding-001)."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel

from app.llm.base import EmbedTask, LLMError, LLMProvider, Message, normalize

log = logging.getLogger("app.llm")

# Google answers these when a model is overloaded ("high demand") or rate-limited: worth a retry
# on the same model, then on a lighter one, before showing the student an error.
RETRYABLE = {429, 500, 503, 504}
RETRY_DELAY_SECONDS = 1.5
# A model that sends nothing for this long is treated as stuck: we move on to the next one.
FIRST_TOKEN_TIMEOUT = 15.0
# Between chunks of an answer that is already arriving.
CHUNK_TIMEOUT = 30.0
# Whole non-streamed calls (quizzes, code review).
COMPLETE_TIMEOUT = 45.0
EMBED_TIMEOUT = 10.0
# A model that timed out or kept failing is skipped for this long, so the next student doesn't wait too.
COOLDOWN_SECONDS = 600.0


class GeminiProvider(LLMProvider):
    name = "gemini"
    supports_embeddings = True

    def __init__(
        self,
        api_key: str,
        chat_model: str,
        fast_model: str,
        embed_model: str,
        embed_dim: int,
        fallback_models: list[str] | None = None,
    ):
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set (get a free key at https://aistudio.google.com/apikey)")
        self.client = genai.Client(api_key=api_key)
        self.chat_model = chat_model
        self.fast_model = fast_model
        self.embed_model = embed_model
        self.embed_dim = embed_dim
        # tried in order when the main model is busy; the fast model is always a last resort
        chain = [chat_model, *(fallback_models or []), fast_model]
        self.chat_chain = list(dict.fromkeys(m for m in chain if m))

    @staticmethod
    def _contents(messages: list[Message]) -> list[types.Content]:
        return [
            types.Content(role="model" if m.role == "assistant" else "user", parts=[types.Part(text=m.content)]) for m in messages
        ]

    # ---------- model health ----------
    _cooldown: dict[str, float] = {}  # model -> time it may be tried again (shared by all requests)

    def _available(self, models: list[str]) -> list[str]:
        now = time.monotonic()
        ok = [m for m in models if self._cooldown.get(m, 0) <= now]
        return ok or models[-1:]  # never skip everything: the last (lightest) model is always tried

    def _rest(self, model: str, why: str) -> None:
        self._cooldown[model] = time.monotonic() + COOLDOWN_SECONDS
        log.warning("gemini model resting", extra={"fields": {"model": model, "why": why, "seconds": COOLDOWN_SECONDS}})

    def _attempts(self, models: list[str]) -> list[tuple[str, float]]:
        """(model, delay before trying it): the first healthy model twice, then each fallback once."""
        models = self._available(models)
        plan = [(models[0], 0.0), (models[0], RETRY_DELAY_SECONDS)]
        plan += [(m, 0.3) for m in models[1:]]
        return plan

    @staticmethod
    def _skippable(e: genai_errors.APIError, is_fallback: bool) -> bool:
        return e.code in RETRYABLE or (is_fallback and e.code == 404)

    async def stream_chat(self, system: str, messages: list[Message], *, temperature: float = 0.4) -> AsyncIterator[str]:
        config = types.GenerateContentConfig(system_instruction=system, temperature=temperature)
        contents = self._contents(messages)
        last = "no model answered"
        stuck: set[str] = set()
        attempts = self._attempts(self.chat_chain)
        first_model = attempts[0][0]
        for model, delay in attempts:
            if model in stuck:
                continue  # it already timed out once in this request; don't make the student wait again
            if delay:
                await asyncio.sleep(delay)
            sent_any = False
            try:
                stream = await asyncio.wait_for(
                    self.client.aio.models.generate_content_stream(model=model, contents=contents, config=config),
                    timeout=FIRST_TOKEN_TIMEOUT,
                )
                chunks = stream.__aiter__()
                while True:
                    try:
                        chunk = await asyncio.wait_for(
                            chunks.__anext__(), timeout=CHUNK_TIMEOUT if sent_any else FIRST_TOKEN_TIMEOUT
                        )
                    except StopAsyncIteration:
                        break
                    if chunk.text:
                        sent_any = True
                        yield chunk.text
                if model != self.chat_model:
                    log.info("answered with fallback model", extra={"fields": {"model": model}})
                return
            except TimeoutError as e:
                if sent_any:
                    raise LLMError(f"Gemini stopped mid-answer ({model})") from e
                stuck.add(model)
                self._rest(model, "timeout")
                last = f"{model} timed out"
            except genai_errors.APIError as e:
                # once words reached the student we can't restart without repeating them
                if sent_any or not self._skippable(e, model != first_model):
                    raise LLMError(f"Gemini error {e.code}: {e.message}") from e
                if e.code in (404, 504):
                    stuck.add(model)
                    self._rest(model, f"error {e.code}")
                last = f"Gemini error {e.code}: {e.message}"
                log.warning("gemini busy, retrying", extra={"fields": {"model": model, "code": e.code}})
            except Exception as e:  # network / proxy errors -> same graceful path
                if sent_any:
                    raise LLMError(f"Gemini request failed: {type(e).__name__}: {e}") from e
                stuck.add(model)
                last = f"{model}: {type(e).__name__}: {e}"
                log.warning("gemini request failed, trying next model", extra={"fields": {"model": model, "error": last}})
        raise LLMError(f"all models busy ({last})")

    async def _complete(self, system: str, prompt: str, *, schema: type[BaseModel] | None, fast: bool) -> str:
        config = types.GenerateContentConfig(system_instruction=system, temperature=0.7)
        if schema is not None:
            # Native structured output: Gemini constrains decoding to the Pydantic schema.
            config.response_mime_type = "application/json"
            config.response_schema = schema
        models = [self.fast_model, *[m for m in self.chat_chain if m != self.fast_model]] if fast else self.chat_chain
        last = "no model answered"
        stuck: set[str] = set()
        attempts = self._attempts(models)
        first_model = attempts[0][0]
        for model, delay in attempts:
            if model in stuck:
                continue
            if delay:
                await asyncio.sleep(delay)
            try:
                resp = await asyncio.wait_for(
                    self.client.aio.models.generate_content(model=model, contents=prompt, config=config),
                    timeout=COMPLETE_TIMEOUT,
                )
                return resp.text or ""
            except TimeoutError:
                stuck.add(model)
                self._rest(model, "timeout")
                last = f"{model} timed out"
            except genai_errors.APIError as e:
                if not self._skippable(e, model != first_model):
                    raise LLMError(f"Gemini error {e.code}: {e.message}") from e
                if e.code in (404, 504):
                    stuck.add(model)
                    self._rest(model, f"error {e.code}")
                last = f"Gemini error {e.code}: {e.message}"
                log.warning("gemini busy, retrying", extra={"fields": {"model": model, "code": e.code}})
            except Exception as e:  # network / proxy errors -> try the next model
                stuck.add(model)
                last = f"{model}: {type(e).__name__}: {e}"
        raise LLMError(f"all models busy ({last})")

    async def embed(self, texts: list[str], task: EmbedTask) -> list[list[float]]:
        out: list[list[float]] = []
        task_type = "RETRIEVAL_DOCUMENT" if task == "document" else "RETRIEVAL_QUERY"
        try:
            for i in range(0, len(texts), 100):  # API batch limit
                resp = await asyncio.wait_for(
                    self.client.aio.models.embed_content(
                        model=self.embed_model,
                        contents=texts[i : i + 100],
                        config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=self.embed_dim),
                    ),
                    timeout=EMBED_TIMEOUT if task == "query" else 120,
                )
                out.extend(normalize(list(e.values)) for e in resp.embeddings)
        except genai_errors.APIError as e:
            raise LLMError(f"Gemini embedding error {e.code}: {e.message}") from e
        except Exception as e:
            raise LLMError(f"Gemini embedding failed: {type(e).__name__}: {e}") from e
        return out
