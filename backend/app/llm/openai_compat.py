"""OpenAI-compatible provider: covers Groq (free tier), OpenAI, and local Ollama/vLLM."""

import json
from collections.abc import AsyncIterator

from openai import APIError, AsyncOpenAI
from pydantic import BaseModel

from app.llm.base import EmbedTask, LLMError, LLMProvider, Message, normalize


class OpenAICompatProvider(LLMProvider):
    def __init__(
        self,
        name: str,
        api_key: str | None,
        model: str,
        base_url: str | None = None,
        embed_model: str | None = None,
        embed_dim: int = 768,
    ):
        if not api_key:
            raise LLMError(f"API key for provider '{name}' is not set")
        self.name = name
        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        self.chat_model = self.fast_model = model
        self.embed_model = embed_model
        self.embed_dim = embed_dim
        self.supports_embeddings = embed_model is not None

    async def stream_chat(self, system: str, messages: list[Message], *, temperature: float = 0.4) -> AsyncIterator[str]:
        msgs = [{"role": "system", "content": system}] + [{"role": m.role, "content": m.content} for m in messages]
        try:
            stream = await self.client.chat.completions.create(
                model=self.chat_model, messages=msgs, temperature=temperature, stream=True
            )
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except APIError as e:
            raise LLMError(f"{self.name} error: {e.message}") from e

    async def _complete(self, system: str, prompt: str, *, schema: type[BaseModel] | None, fast: bool) -> str:
        if schema is not None:
            system = (
                f"{system}\n\nReply with ONLY a JSON object matching this JSON schema:\n{json.dumps(schema.model_json_schema())}"
            )
        kwargs = {"response_format": {"type": "json_object"}} if schema is not None else {}
        try:
            resp = await self.client.chat.completions.create(
                model=self.chat_model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                temperature=0.7,
                **kwargs,
            )
        except APIError as e:
            raise LLMError(f"{self.name} error: {e.message}") from e
        return resp.choices[0].message.content or ""

    async def embed(self, texts: list[str], task: EmbedTask) -> list[list[float]]:
        if not self.embed_model:
            raise LLMError(f"{self.name} has no embedding model configured")
        try:
            resp = await self.client.embeddings.create(model=self.embed_model, input=texts, dimensions=self.embed_dim)
        except APIError as e:
            raise LLMError(f"{self.name} embedding error: {e.message}") from e
        return [normalize(d.embedding) for d in resp.data]
