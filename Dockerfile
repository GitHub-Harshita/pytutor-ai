# Hugging Face Spaces (Docker SDK): the whole app in one container on port 7860.
# The frontend is built with Node, then the FastAPI backend serves it next to the API.
# Secrets to add in the Space settings: GEMINI_API_KEY, JWT_SECRET.

# ---------- 1) build the frontend ----------
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# empty API URL = same origin (the backend below serves both)
ENV VITE_API_URL=""
RUN npm run build

# ---------- 2) backend dependencies ----------
FROM python:3.13-slim AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /venv
COPY backend/requirements.txt .
RUN /venv/bin/pip install -r requirements.txt

# ---------- 3) runtime ----------
FROM python:3.13-slim
# Spaces run the container as uid 1000
RUN useradd --create-home --uid 1000 user
ENV PATH="/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    APP_ENV=prod PORT=7860 STATIC_DIR=/home/user/app/static \
    LLM_PROVIDER=gemini AUTO_INGEST=true LOG_LEVEL=INFO \
    CORS_ORIGINS=""
COPY --from=deps /venv /venv
# the app folder must belong to `user` so SQLite can create its database file there
RUN mkdir -p /home/user/app && chown user:user /home/user/app
WORKDIR /home/user/app
COPY --chown=user:user backend/app ./app
COPY --chown=user:user backend/scripts ./scripts
COPY --chown=user:user backend/evals ./evals
COPY --chown=user:user --from=web /web/dist ./static
COPY --chown=user:user deploy/hf/start.sh ./start.sh
USER user
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/health')"
CMD ["sh", "./start.sh"]
