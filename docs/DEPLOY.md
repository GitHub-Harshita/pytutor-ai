# Deploying PyTutor AI to Google Cloud

Target setup (all have free tiers, so a portfolio project costs ~₹0 at low traffic):

| Piece | Service | Why |
|---|---|---|
| Backend API | **Cloud Run** (`pytutor-api`) | Runs the Docker image, scales to zero, HTTPS + SSE out of the box |
| Frontend | **Cloud Run** (`pytutor-web`) | nginx serving the built React app |
| Database | **Neon** Postgres (with `pgvector`) | Free serverless Postgres; Cloud SQL has no free tier |
| Secrets | **Secret Manager** | API key, DB URL and JWT secret never live in code or images |
| Images | **Artifact Registry** + **Cloud Build** | Builds in the cloud, so you don't even need Docker locally |
| LLM | **Gemini API** free tier | Chat, structured JSON and embeddings |

Region: `asia-south1` (Mumbai): lowest latency for users in India.

---

## 1. One-time accounts

1. **Google Cloud:** create a project at <https://console.cloud.google.com>, note its **Project ID**, and enable billing
   (required for Cloud Run even when you stay inside the free tier). Set a **budget alert** (Billing → Budgets) of e.g. ₹500
   so you get an email long before any real charge.
2. **Gemini key:** <https://aistudio.google.com/apikey> → *Create API key*.
3. **Neon database:** <https://neon.tech> → new project (region: Asia Pacific / Singapore is closest) → copy the
   connection string (`postgresql://user:password@ep-xxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require`).
   pgvector is available on Neon; the app runs `CREATE EXTENSION IF NOT EXISTS vector` itself on first start.

## 2. Install and log in to the gcloud CLI

Install: <https://cloud.google.com/sdk/docs/install>, then:

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
```

## 3. Deploy

From the repository root (macOS/Linux, or Windows via WSL / Git Bash):

```bash
export PROJECT_ID=YOUR_PROJECT_ID
./deploy/gcp/deploy.sh
```

The first run asks for the Gemini key and the Neon connection string and stores them in Secret Manager
(a JWT secret is generated for you). It then:

1. builds the backend image with Cloud Build and deploys `pytutor-api`,
2. builds the frontend with the API URL baked in and deploys `pytutor-web`,
3. adds the frontend URL to the backend's CORS allow-list,
4. prints the app URL, the API docs URL and the health URL.

On first start the backend creates the tables, the HNSW vector index and embeds the knowledge base (~60 chunks).

Later deploys (after code changes):

```bash
./deploy/gcp/deploy.sh --skip-secrets
```

## 4. Check it

```bash
curl https://pytutor-api-xxxx.a.run.app/health/ready
# {"status":"ok","db":true,"llm_provider":"gemini","knowledge_chunks":62}
```

Logs: Cloud Console → Cloud Run → `pytutor-api` → **Logs**. They are structured JSON, so you can filter with e.g.
`jsonPayload.message="tutor.answer"` to see model latency per answer.

## 5. Optional

- **Custom domain:** Cloud Run → Manage custom domains (or put Firebase Hosting in front).
- **Groq as a backup model:** create secret `pytutor-groq-key`, then redeploy the API with
  `--set-env-vars LLM_PROVIDER=groq --set-secrets GROQ_API_KEY=pytutor-groq-key:latest` (RAG falls back to keyword
  retrieval because Groq has no embeddings endpoint).
- **Run the evals against production data:** `DATABASE_URL=<neon-url> GEMINI_API_KEY=... python -m evals.run_evals`.
- **Continuous deployment:** add a GitHub Actions job using `google-github-actions/auth` with Workload Identity
  Federation and call `deploy.sh --skip-secrets` on pushes to `main`.

## Costs and limits to know

- Cloud Run with `--min-instances 0` scales to zero: the first request after idle takes a few seconds (cold start).
  Set `--min-instances 1` on the API for demos/interviews (this costs money, so turn it back to 0 afterwards).
- The Gemini free tier is rate-limited and Google may use free-tier prompts to improve its products: fine for a demo,
  not for private student data. Move to the paid tier for a real school deployment.
- The in-memory rate limiter is per instance; with `--max-instances` > 1, use Redis for exact limits.

## Updating the knowledge base

Edit `backend/app/content/lessons.json` or add markdown files to `backend/app/content/kb/`, then rebuild the index:

```bash
cd backend
DATABASE_URL=<neon-url> GEMINI_API_KEY=<key> python -m scripts.ingest --force
```
