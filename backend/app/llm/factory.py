"""Builds the configured LLM provider once per process."""

from functools import lru_cache

from app.core.config import get_settings
from app.llm.base import LLMProvider


@lru_cache
def get_llm() -> LLMProvider:
    s = get_settings()
    match s.llm_provider:
        case "gemini":
            from app.llm.gemini import GeminiProvider

            fallbacks = [m.strip() for m in s.gemini_fallback_models.split(",") if m.strip()]
            return GeminiProvider(
                s.gemini_api_key or "", s.gemini_model, s.gemini_fast_model, s.gemini_embed_model, s.embed_dim, fallbacks
            )
        case "groq":
            from app.llm.openai_compat import OpenAICompatProvider

            # Groq has no embeddings endpoint -> RAG falls back to keyword (BM25) retrieval.
            return OpenAICompatProvider("groq", s.groq_api_key, s.groq_model, s.groq_base_url, None, s.embed_dim)
        case "openai":
            from app.llm.openai_compat import OpenAICompatProvider

            return OpenAICompatProvider(
                "openai", s.openai_api_key, s.openai_model, s.openai_base_url, s.openai_embed_model, s.embed_dim
            )
        case _:
            from app.llm.mock import MockProvider

            return MockProvider(s.embed_dim)
