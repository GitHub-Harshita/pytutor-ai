import os
import tempfile

# Configure BEFORE the app is imported: offline mock LLM + throwaway SQLite DB.
_tmp = tempfile.mkdtemp()
os.environ.update(
    APP_ENV="test",
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db"),  # CI also runs on Postgres
    LLM_PROVIDER="mock",
    AUTO_INGEST="true",
    RATE_LIMIT_PER_MINUTE="1000",
    JWT_SECRET="test-secret-that-is-long-enough-for-hs256-ok",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # `with` runs the lifespan (create tables + ingest knowledge base)
        yield c


@pytest.fixture
def auth(client):
    """Headers for a brand-new guest user (fresh progress for every test)."""
    r = client.post("/api/auth/guest", json={"name": "Arjun"})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def parse_sse(text: str) -> list[tuple[str, dict]]:
    import json

    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        events.append((lines["event"], json.loads(lines["data"])))
    return events


@pytest.fixture(autouse=True)
def _isolated_voice_cache(monkeypatch, tmp_path):
    """Each test gets its own empty voice-clip folder (never the real ./tts-cache)."""
    from app.services import tts

    monkeypatch.setattr(tts, "cache_dir", lambda: tmp_path / "tts-cache")
    (tmp_path / "tts-cache").mkdir()
    tts.clear_cache()
