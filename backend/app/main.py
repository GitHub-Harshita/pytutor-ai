"""FastAPI application entrypoint."""

import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text

from app.core.config import get_settings
from app.core.logging import request_id_var, setup_logging
from app.db import SessionLocal, init_db
from app.llm.base import LLMError
from app.llm.factory import get_llm
from app.models import KnowledgeChunk
from app.rag.ingest import ingest
from app.routers import admin, auth, chat, lessons, practice, progress, quiz, tts
from app.schemas import HealthOut
from app.services import tts as voice

settings = get_settings()
setup_logging(settings.log_level)
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if settings.auto_ingest:
        try:
            with SessionLocal() as db:
                n = await ingest(db, get_llm())
                if n:
                    log.info("built knowledge base on startup", extra={"fields": {"chunks": n}})
        except LLMError as e:  # missing key etc.: app still serves lessons, AI endpoints return 503
            log.warning("skipping knowledge-base ingest", extra={"fields": {"error": str(e)}})
    warm = None
    if settings.tts_warmup and voice.available():
        warm = asyncio.create_task(voice.warm_lessons())  # lesson voice, in the background
    yield
    if warm:
        warm.cancel()


app = FastAPI(
    title="PyTutor AI API",
    version="2.0.0",
    description="AI Python tutor: RAG chat, adaptive quizzes, AI code review and learner analytics.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    token = request_id_var.set(rid)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error")
        response = JSONResponse({"detail": "Something went wrong on our side."}, status_code=500)
    response.headers["x-request-id"] = rid
    if request.url.path not in ("/health",):
        log.info(
            "request",
            extra={
                "fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": int((time.perf_counter() - started) * 1000),
                }
            },
        )
    request_id_var.reset(token)
    return response


for r in (auth, lessons, chat, quiz, practice, progress, tts, admin):
    app.include_router(r.router)


@app.get("/health", response_model=HealthOut, tags=["ops"])
def health():
    """Liveness probe: cheap, no dependencies."""
    return HealthOut(status="ok")


@app.get("/health/ready", response_model=HealthOut, tags=["ops"])
def ready():
    """Readiness probe: checks the database and reports the AI configuration."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            chunks = db.scalar(select(func.count(KnowledgeChunk.id)))
        db_ok = True
    except Exception:
        db_ok, chunks = False, None
    return HealthOut(status="ok" if db_ok else "degraded", db=db_ok, llm_provider=settings.llm_provider, knowledge_chunks=chunks)


# ---------- single-container deploys (e.g. Hugging Face Spaces) ----------
# The built frontend is served from this same server, so the app needs one URL and no CORS.
# Registered last: every API route above wins over the catch-all.
if settings.static_dir:
    import mimetypes
    from pathlib import Path

    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    mimetypes.add_type("application/wasm", ".wasm")  # Pyodide (Python in the browser)
    mimetypes.add_type("text/javascript", ".mjs")
    static_root = Path(settings.static_dir).resolve()
    if (static_root / "index.html").is_file():
        if (static_root / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=static_root / "assets"), name="assets")

        @app.middleware("http")
        async def static_headers(request: Request, call_next):
            response = await call_next(request)
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
            # no X-Frame-Options: Hugging Face shows the app inside an iframe on huggingface.co
            response.headers.setdefault("Permissions-Policy", "microphone=(self), camera=()")
            if request.url.path.startswith("/assets/"):
                response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return response

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str):
            if path.startswith(("api/", "health")):
                return JSONResponse({"detail": "Not Found"}, status_code=404)
            file = (static_root / path).resolve()
            if path and file.is_file() and static_root in file.parents:
                return FileResponse(file)
            # single-page app: unknown paths get index.html
            return FileResponse(static_root / "index.html", headers={"Cache-Control": "no-cache"})

        log.info("serving frontend", extra={"fields": {"dir": str(static_root)}})
    else:
        log.warning("STATIC_DIR has no index.html; not serving the frontend", extra={"fields": {"dir": str(static_root)}})
