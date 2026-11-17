"""Google Gemini provider (free tier: Flash / Flash-Lite + gemini-embedding-001)."""

import asyncio
import logging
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

    def _attempts(self, models: list[str]) -> list[tuple[str, float]]:
        """(model, delay before trying it): the first model twice, then each fallback once."""
        plan = [(models[0], 0.0), (models[0], RETRY_DELAY_SECONDS)]
        plan += [(m, 0.3) for m in models[1:]]
        return plan

    async def stream_chat(self, system: str, messages: list[Message], *, temperature: float = 0.4) -> AsyncIterator[str]:
        config = types.GenerateContentConfig(system_instruction=system, temperature=temperature)
        contents = self._contents(messages)
        last: genai_errors.APIError | None = None
        for model, delay in self._attempts(self.chat_chain):
            if delay:
                await asyncio.sleep(delay)
            sent_any = False
            try:
                stream = await self.client.aio.models.generate_content_stream(model=model, contents=contents, config=config)
                async for chunk in stream:
                    if chunk.text:
                        sent_any = True
                        yield chunk.text
                if model != self.chat_model:
                    log.info("answered with fallback model", extra={"fields": {"model": model}})
                return
            except genai_errors.APIError as e:
                # once words reached the student we can't restart without repeating them
                fallback = model != self.chat_chain[0]
                # once words reached the student we can't restart without repeating them;
                # a fallback model that doesn't exist (404) is skipped rather than fatal
                if sent_any or not (e.code in RETRYABLE or (fallback and e.code == 404)):
                    raise LLMError(f"Gemini error {e.code}: {e.message}") from e
                last = e
                log.warning("gemini busy, retrying", extra={"fields": {"model": model, "code": e.code}})
            except Exception as e:  # network / timeout / proxy errors -> same graceful path
                raise LLMError(f"Gemini request failed: {type(e).__name__}: {e}") from e
        raise LLMError(f"Gemini error {last.code if last else '?'}: all models busy ({last.message if last else ''})")

    async def _complete(self, system: str, prompt: str, *, schema: type[BaseModel] | None, fast: bool) -> str:
        config = types.GenerateContentConfig(system_instruction=system, temperature=0.7)
        if schema is not None:
            # Native structured output: Gemini constrains decoding to the Pydantic schema.
            config.response_mime_type = "application/json"
            config.response_schema = schema
        models = [self.fast_model, *[m for m in self.chat_chain if m != self.fast_model]] if fast else self.chat_chain
        last: genai_errors.APIError | None = None
        for model, delay in self._attempts(models):
            if delay:
                await asyncio.sleep(delay)
            try:
                resp = await self.client.aio.models.generate_content(model=model, contents=prompt, config=config)
                return resp.text or ""
            except genai_errors.APIError as e:
                if not (e.code in RETRYABLE or (model != models[0] and e.code == 404)):
                    raise LLMError(f"Gemini error {e.code}: {e.message}") from e
                last = e
                log.warning("gemini busy, retrying", extra={"fields": {"model": model, "code": e.code}})
            except Exception as e:  # network / timeout / proxy errors -> same graceful path
                raise LLMError(f"Gemini request failed: {type(e).__name__}: {e}") from e
        raise LLMError(f"Gemini error {last.code if last else '?'}: all models busy ({last.message if last else ''})")

    async def embed(self, texts: list[str], task: EmbedTask) -> list[list[float]]:
        out: list[list[float]] = []
        task_type = "RETRIEVAL_DOCUMENT" if task == "document" else "RETRIEVAL_QUERY"
        try:
            for i in range(0, len(texts), 100):  # API batch limit
                resp = await self.client.aio.models.embed_content(
                    model=self.embed_model,
                    contents=texts[i : i + 100],
                    config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=self.embed_dim),
                )
                out.extend(normalize(list(e.values)) for e in resp.embeddings)
        except genai_errors.APIError as e:
            raise LLMError(f"Gemini embedding error {e.code}: {e.message}") from e
        except Exception as e:
            raise LLMError(f"Gemini embedding failed: {type(e).__name__}: {e}") from e
        return out
