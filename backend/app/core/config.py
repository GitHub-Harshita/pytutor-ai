"""Application settings, loaded from environment variables / .env (12-factor style)."""

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- app ---
    app_name: str = "PyTutor AI"
    app_env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    # --- database ---
    # SQLite for zero-setup local dev; Postgres (+pgvector) in docker-compose / cloud.
    database_url: str = "sqlite:///./pytutor.db"
    # Single-container deploys (Hugging Face Spaces): folder with the built frontend to serve at "/".
    static_dir: str = ""

    # --- auth ---
    jwt_secret: str = "change-me-in-production-please-use-a-long-random-string"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7

    # --- LLM ---
    # gemini (free tier) | groq (free tier) | openai | mock (offline, used by tests)
    llm_provider: Literal["gemini", "groq", "openai", "mock"] = "gemini"

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.8-flash"  # tutor chat + code review
    gemini_fast_model: str = "gemini-3.5-flash-lite"  # quiz generation, cheap/fast calls
    # comma-separated; tried when the main model is busy (503 "high demand") or rate-limited (429).
    # The fast model is always tried last.
    gemini_fallback_models: str = ""
    gemini_embed_model: str = "gemini-embedding-001"

    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-20b"
    groq_base_url: str = "https://api.groq.com/openai/v1"

    openai_api_key: str | None = None
    openai_model: str = "gpt-5-mini"
    openai_embed_model: str = "text-embedding-3-small"
    openai_base_url: str | None = None

    embed_dim: int = 768

    # --- admin page ---
    # Comma-separated emails that may open the Admin page (signed-up accounts, not guests).
    admin_emails: str = ""

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    # --- email (password reset codes) ---
    # Any SMTP account works: Gmail (app password), AWS SES, Brevo... Leave SMTP_HOST empty to turn
    # email off; in dev the reset code is then printed in the backend window instead.
    smtp_host: str = ""
    smtp_port: int = 587  # 587 = STARTTLS, 465 = SSL
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""  # e.g. "PyTutor AI <you@gmail.com>"; defaults to SMTP_USER
    reset_code_minutes: int = 15

    # --- natural voice (text-to-speech) ---
    # auto = use Gemini TTS whenever GEMINI_API_KEY is set (works with any LLM_PROVIDER); off = browser voice only
    tts_provider: Literal["auto", "gemini", "off"] = "auto"
    tts_model: str = "gemini-3.8-flash-tts"  # most natural; gemini-3.8-flash-lite-tts is faster/cheaper
    tts_fallback_model: str = "gemini-3.8-flash-lite-tts"  # used when the main voice model is busy
    tts_voice: str = "Sulafat"  # warm female voice; see app/services/tts.py VOICES
    tts_style: str = (
        "Warm, friendly and encouraging Indian woman in her early thirties, a patient school teacher. "
        "Natural, conversational Indian English with an Indian accent, comfortable with Hinglish words. "
        "Smiling, relaxed pace, natural pauses between sentences, never robotic or announcer-like."
    )
    tts_language: str = ""  # e.g. en-IN; empty lets the model follow the text (handles Hinglish)
    tts_timeout_seconds: float = 20
    tts_max_chars: int = 600  # per request; the frontend splits long answers into sentences
    tts_cache_mb: int = 64  # in memory
    # Clips are also saved on disk, so they survive restarts. Empty = /data/tts-cache when the
    # server has a /data folder (Docker/AWS), else ./tts-cache.
    tts_cache_dir: str = ""
    # Pre-generate the voice for every lesson in the background, gently (one clip every
    # TTS_WARMUP_INTERVAL seconds) so the free quota is shared with real students.
    tts_warmup: bool = True
    tts_warmup_interval: float = 20
    tts_rate_limit_per_minute: int = 40

    # --- RAG ---
    rag_top_k: int = 4
    auto_ingest: bool = True  # build the knowledge index on startup if it's empty

    # --- safety / cost controls ---
    rate_limit_per_minute: int = 20
    max_message_chars: int = 2000
    max_history_turns: int = 8

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        # Neon / Render / Heroku hand out postgres:// or postgresql://: pin the psycopg3 driver.
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://") :]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
