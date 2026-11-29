---
title: PyTutor AI Ms Aanya
emoji: 🐍
colorFrom: indigo
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
short_description: AI Python teacher with voice, quizzes and live code
---

# PyTutor AI: an AI Python teacher for beginners

Ms. Aanya teaches Python to school and college students in India. She explains every lesson out loud, walks
through code line by line on a chalkboard, answers questions grounded in the course material (in English, Hindi
or Hinglish), writes quizzes at each student's level, and reviews their practice code without giving away the answer.

**Live demo:** `<soon>` · **API docs:** `<soon>`

<!-- Add 2 or 3 screenshots here: notebook lesson, chalkboard code lesson, chat with sources -->

---

## What makes it an AI-engineering project (not just a chatbot)

| Capability | How it works | Where |
|---|---|---|
| **RAG tutor with citations** | Course lessons + notes are chunked (code-fence aware), embedded with `gemini-embedding-001` (768-d, normalised) and stored in **Postgres + pgvector** with an **HNSW** index. Retrieval is **hybrid**: dense vectors + **BM25**, merged with **Reciprocal Rank Fusion**, boosted for the current lesson, de-duplicated per document. Answers cite `[1]`, `[2]` and the UI links each citation back to its lesson. | `backend/app/rag/` |
| **Streaming** | Answers stream token-by-token over **Server-Sent Events** (`POST /api/chat/stream`), with time-to-first-token and latency logged per answer. | `services/tutor.py` |
| **Structured output with validation** | Quizzes and code reviews use the model's native JSON-schema mode, are validated with **Pydantic** (e.g. 4 distinct options, answer index in range) and **retried once with the validation error**. If the model still fails, the app falls back to a static quiz/rule-based review, it never crashes. | `llm/base.py`, `services/quiz.py` |
| **Adaptive difficulty** | A learner model computes difficulty-weighted mastery per topic from recent quiz attempts → easy / medium / hard questions, weak-topic detection and a "what next" recommendation. | `services/progress.py` |
| **AI code review that doesn't cheat** | Student code runs **in the browser** (Pyodide/WebAssembly, sandboxed, time-limited); test results + line-numbered code go to the LLM, which returns hints, not solutions. Deterministic checks (syntax via `ast`, forbidden constructs like `[::-1]`) override the model. | `services/review.py`, `frontend/src/lib/pyodide.worker.js` |
| **Provider-agnostic LLM layer** | One interface, three backends: **Gemini** (free tier, default), **Groq** (free, OpenAI-compatible), **OpenAI**; plus a deterministic **mock** for tests/CI. Switch with one env var. | `backend/app/llm/` |
| **Evaluation harness** | `evals/run_evals.py` measures retrieval hit-rate and MRR, keyword coverage, citation rate, latency and **LLM-as-judge** scores (correctness, clarity, beginner-friendliness). CI fails if retrieval hit-rate drops below 0.8. | `backend/evals/` |
| **Guardrails & cost control** | Prompt-injection-resistant system prompt (context = data), topic steering, input length caps, history window, per-user rate limiting on every LLM endpoint, versioned prompts. | `prompts.py`, `core/rate_limit.py` |
| **Feedback loop** | Every answer is logged with model, sources and latency; 👍/👎 ratings are stored: the raw material for future evals or fine-tuning. | `models.ChatLog` |

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React + TypeScript UI]
    PY[Pyodide worker<br/>runs student code]
    TTS[Web Speech<br/>voice in / out]
  end
  subgraph "Cloud Run"
    WEB[nginx<br/>static site]
    API[FastAPI]
  end
  DB[(Neon Postgres<br/>+ pgvector)]
  LLM[Gemini API<br/>chat · JSON · embeddings]

  UI -->|HTTPS + SSE| API
  UI --- PY
  UI --- TTS
  WEB -.serves.-> UI
  API -->|SQLAlchemy| DB
  API -->|hybrid retrieval| DB
  API --> LLM
```

**Request flow for a question:** student asks → BM25 + vector search (pgvector) → RRF fusion → top-k chunks
merged per lesson → grounded system prompt → Gemini streams tokens → SSE to the browser → answer logged with
sources + latency → optional thumbs feedback.

## Tech stack

- **Backend:** Python 3.13, FastAPI, SQLAlchemy 2, Pydantic v2, PostgreSQL + pgvector (SQLite for zero-setup dev), JWT auth (bcrypt), google-genai, openai SDK, pytest, ruff
- **Frontend:** React 19, TypeScript, Vite, Zustand, Monaco editor (self-hosted, slim build), Pyodide (self-hosted WebAssembly Python), react-markdown, Web Speech API
- **Infra:** Docker (multi-stage, non-root), docker-compose, Google Cloud Run, Artifact Registry, Cloud Build, Secret Manager, Neon Postgres, GitHub Actions CI

## Quick start (local, no Docker)

You need Python 3.12+ and Node 22+.

```bash
# 1. Backend
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                 # add your free GEMINI_API_KEY
uvicorn app.main:app --reload        # http://localhost:8000/docs

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev                          # http://localhost:5173
```

No API key yet? Set `LLM_PROVIDER=mock` in `backend/.env`: everything works offline with canned answers.

### Deploy to AWS (EC2)

On a fresh Ubuntu 24.04 EC2 server (ports 22, 80 and 443 open):

```
git clone https://github.com/<you>/pytutor-ai.git && cd pytutor-ai
bash deploy/aws/setup-ec2.sh
```

It installs Docker, asks for your Gemini key (and optionally a Gmail app password for
"Forgot password" emails), builds the root `Dockerfile`, keeps the database in `~/pytutor-data`,
and serves the app over free HTTPS at `https://<ip-with-dashes>.sslip.io` via Caddy.
Ship new code with `bash deploy/aws/update.sh`.
See who signed up and how they're learning (server only, never on the website) with
`bash deploy/aws/users.sh`, or `bash deploy/aws/users.sh their@email.com` for one student.

### Deploy to Hugging Face Spaces

The root `Dockerfile` runs the whole app (frontend + API) in one container on port 7860.

```
pip install huggingface_hub
python deploy/hf/push_to_space.py your-name/your-space
```

It replaces the Space's files with this project (never uploading `.env`, `.venv` or `node_modules`)
and can save `GEMINI_API_KEY` and `JWT_SECRET` as Space secrets. Without persistent storage the
SQLite database lives in the container, so progress resets when the Space restarts; set a
`DATABASE_URL` secret (e.g. free Neon/Supabase Postgres) to keep it.

### Ms. Aanya's natural voice

With a `GEMINI_API_KEY` set, Ms. Aanya speaks with Gemini's neural text-to-speech
(`gemini-3.8-flash-tts`, free tier), which sounds like a real person, not the robotic
browser voice. The backend serves it at `POST /api/tts` and caches every clip, so repeated
lines don't use quota again. Pick her voice in **Settings → Her voice** (default *Sulafat*, warm).
If there's no key, the free quota runs out or you're offline, she switches to the browser voice
automatically. Settings for this are in `backend/.env` (`TTS_MODEL`, `TTS_VOICE`, `TTS_PROVIDER=off`).

### With Docker (Postgres + pgvector, production-like)

```bash
echo "GEMINI_API_KEY=your-key" > .env
docker compose up --build            # web: http://localhost:8080   api: http://localhost:8000/docs
```

## Tests and evals

```bash
cd backend
pytest                                            # 46 tests, offline (mock LLM)
TEST_DATABASE_URL=postgresql://... pytest         # same suite on Postgres + pgvector
python -m evals.run_evals                         # real model + LLM-as-judge -> evals/reports/
LLM_PROVIDER=mock python -m evals.run_evals --no-judge --min-hit-rate 0.8   # CI gate
```

The content tests execute every lesson's example code and check that the output shown to students is
exactly what Python prints (this caught 3 wrong outputs in the original lessons).

## Deploy

One script deploys both services to Cloud Run in Mumbai (`asia-south1`): see **[docs/DEPLOY.md](docs/DEPLOY.md)**.

```bash
export PROJECT_ID=your-gcp-project
./deploy/gcp/deploy.sh
```

## API overview

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/signup` · `/login` · `/guest` | JWT auth |
| GET | `/api/lessons/all` | Syllabus + lesson content |
| POST | `/api/chat/stream` | RAG tutor answer (SSE: `sources`, `token`, `done`) |
| POST | `/api/chat/{id}/feedback` | 👍 / 👎 on an answer |
| POST | `/api/quiz/generate` | Adaptive AI quiz (validated JSON, static fallback) |
| POST | `/api/quiz/attempts` | Record an answer (feeds mastery) |
| GET | `/api/practice` | Problems with test cases |
| POST | `/api/practice/{id}/submit` · `/review` | Record result · AI code review |
| GET | `/api/progress` | Mastery, weak topics, streak, recommendation |
| GET | `/health` · `/health/ready` | Liveness · readiness (DB + KB size) |

## Project structure

```
backend/
  app/
    main.py            FastAPI app, middleware (request id, JSON logs), health
    core/              settings, security (JWT/bcrypt), logging, rate limiter
    llm/               provider interface + gemini / openai-compatible / mock
    rag/               ingest (chunking + embeddings) and hybrid retriever
    services/          tutor (RAG + streaming), quiz, review, progress (learner model)
    routers/           auth, lessons, chat, quiz, practice, progress
    content/           lessons.json, practice.json, kb/*.md (knowledge base)
    prompts.py         versioned prompts
  evals/               dataset + eval runner (retrieval, keywords, LLM-as-judge)
  tests/               pytest suite
frontend/
  src/components/      Notebook, Chalkboard, Chat, TutorPanel, QuizCard, Practice, Compiler, Dashboard…
  src/lib/             speech (TTS), voice commands, Pyodide client + worker, Monaco, tutor streaming
deploy/gcp/            Cloud Run deploy script + Cloud Build config
.github/workflows/     CI: lint, tests (SQLite + Postgres), eval gate, frontend build, Docker builds
```

## Roadmap ideas

- Move rate limiting to Redis for multi-instance scaling
- Alembic migrations
- Fine-tune / distil a small model on rated chat logs
- Teacher dashboard for a whole class
- Server-side code grading in a gVisor sandbox for anti-cheat

## License

MIT, see [LICENSE](LICENSE).
