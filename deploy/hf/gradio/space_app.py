"""Hugging Face Space entry point (Gradio SDK, free CPU basic).

New Docker Spaces need a paid plan, so the free Space uses the Gradio SDK: Hugging Face just runs
this file. It starts the PyTutor FastAPI app (API + the pre-built frontend in ./static) on port 7860.
Gradio itself isn't used.

Space secrets: GEMINI_API_KEY (chat + natural voice), JWT_SECRET (login tokens).
Optional: DATABASE_URL (Postgres) so progress survives restarts.
"""

import os
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "backend"))  # the backend package is called `app`

os.environ.setdefault("APP_ENV", "prod")
os.environ.setdefault("STATIC_DIR", str(HERE / "static"))
os.environ.setdefault("LLM_PROVIDER", "gemini")
os.environ.setdefault("AUTO_INGEST", "true")
os.environ.setdefault("CORS_ORIGINS", "")  # frontend and API share one origin

if not os.environ.get("DATABASE_URL"):
    data = Path("/data")  # persistent storage, if the Space has it
    db = (
        data / "pytutor.db"
        if data.is_dir() and os.access(data, os.W_OK)
        else HERE / "pytutor.db"
    )
    os.environ["DATABASE_URL"] = f"sqlite:///{db.as_posix()}"
if not os.environ.get("JWT_SECRET"):
    print(
        "WARNING: JWT_SECRET secret is not set; using a random one (everyone is signed out on restart).",
        file=sys.stderr,
    )
    os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "7860")),
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
