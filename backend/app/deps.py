"""Shared FastAPI dependencies."""

from functools import lru_cache

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import RateLimiter
from app.core.security import decode_access_token
from app.db import get_db
from app.llm.base import LLMError, LLMProvider
from app.llm.factory import get_llm
from app.models import User

bearer = HTTPBearer(auto_error=False)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    user_id = decode_access_token(creds.credentials) if creds else None
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in again.", headers={"WWW-Authenticate": "Bearer"})
    return user


def llm() -> LLMProvider:
    try:
        return get_llm()
    except LLMError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"AI service not configured: {e}") from e


@lru_cache
def _limiter() -> RateLimiter:
    return RateLimiter(get_settings().rate_limit_per_minute)


def ai_rate_limit(user: User = Depends(current_user)) -> User:
    """Applied to every endpoint that calls the LLM: protects the free-tier quota."""
    _limiter().check(f"user:{user.id}")
    return user
