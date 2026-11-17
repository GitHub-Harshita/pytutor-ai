#!/usr/bin/env bash
# Deploys PyTutor AI to Google Cloud Run (backend + frontend as two services).
#
# Prerequisites (one time, see docs/DEPLOY.md):
#   - gcloud CLI installed and `gcloud auth login` done
#   - a GCP project with billing enabled (Cloud Run has a free monthly tier)
#   - a Neon Postgres database (free) -> its connection string
#   - a Gemini API key (free) from https://aistudio.google.com/apikey
#
# Usage:
#   export PROJECT_ID=my-project-id
#   ./deploy/gcp/deploy.sh            # first time: also creates secrets (prompts for values)
#   ./deploy/gcp/deploy.sh --skip-secrets   # later deploys
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID first, e.g. export PROJECT_ID=pytutor-ai-123}"
REGION="${REGION:-asia-south1}"          # Mumbai: closest to students in India
REPO="${REPO:-pytutor}"
API_SERVICE="${API_SERVICE:-pytutor-api}"
WEB_SERVICE="${WEB_SERVICE:-pytutor-web}"
TAG="${TAG:-$(git rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)}"
REGISTRY="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

gcloud config set project "$PROJECT_ID" >/dev/null

echo "==> Enabling APIs (safe to re-run)"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com secretmanager.googleapis.com

echo "==> Artifact Registry repository"
gcloud artifacts repositories describe "$REPO" --location "$REGION" >/dev/null 2>&1 ||
  gcloud artifacts repositories create "$REPO" --repository-format docker --location "$REGION" --description "PyTutor AI images"

create_secret() { # name, prompt
  local name=$1 prompt=$2 value
  if gcloud secrets describe "$name" >/dev/null 2>&1; then
    echo "    secret $name already exists (add a new version in the console to change it)"
    return
  fi
  read -rsp "    $prompt: " value; echo
  printf '%s' "$value" | gcloud secrets create "$name" --data-file=- --replication-policy automatic
}

if [[ "${1:-}" != "--skip-secrets" ]]; then
  echo "==> Secrets (stored in Secret Manager, never in the image)"
  create_secret pytutor-gemini-key "Gemini API key"
  create_secret pytutor-database-url "Neon connection string (postgresql://...)"
  if ! gcloud secrets describe pytutor-jwt-secret >/dev/null 2>&1; then
    python3 -c "import secrets; print(secrets.token_urlsafe(48), end='')" |
      gcloud secrets create pytutor-jwt-secret --data-file=- --replication-policy automatic
    echo "    generated pytutor-jwt-secret"
  fi
  # Let Cloud Run's runtime service account read them
  PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format 'value(projectNumber)')
  SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
  for s in pytutor-gemini-key pytutor-database-url pytutor-jwt-secret; do
    gcloud secrets add-iam-policy-binding "$s" --member "serviceAccount:$SA" --role roles/secretmanager.secretAccessor >/dev/null
  done
fi

echo "==> Building backend image with Cloud Build"
gcloud builds submit "$ROOT/backend" --tag "$REGISTRY/api:$TAG"

echo "==> Deploying backend"
gcloud run deploy "$API_SERVICE" \
  --image "$REGISTRY/api:$TAG" \
  --region "$REGION" \
  --allow-unauthenticated \
  --port 8000 \
  --memory 512Mi --cpu 1 \
  --min-instances 0 --max-instances 3 \
  --timeout 300 \
  --set-env-vars "APP_ENV=prod,LLM_PROVIDER=gemini,AUTO_INGEST=true" \
  --set-secrets "GEMINI_API_KEY=pytutor-gemini-key:latest,DATABASE_URL=pytutor-database-url:latest,JWT_SECRET=pytutor-jwt-secret:latest"

API_URL=$(gcloud run services describe "$API_SERVICE" --region "$REGION" --format 'value(status.url)')
echo "    API: $API_URL"

echo "==> Building frontend image (API URL baked in)"
gcloud builds submit "$ROOT/frontend" \
  --config "$ROOT/deploy/gcp/cloudbuild.frontend.yaml" \
  --substitutions "_IMAGE=$REGISTRY/web:$TAG,_API_URL=$API_URL"

echo "==> Deploying frontend"
gcloud run deploy "$WEB_SERVICE" \
  --image "$REGISTRY/web:$TAG" \
  --region "$REGION" \
  --allow-unauthenticated \
  --port 8080 \
  --memory 256Mi \
  --min-instances 0 --max-instances 3

WEB_URL=$(gcloud run services describe "$WEB_SERVICE" --region "$REGION" --format 'value(status.url)')

echo "==> Allowing the frontend origin in backend CORS"
gcloud run services update "$API_SERVICE" --region "$REGION" --update-env-vars "^@^CORS_ORIGINS=$WEB_URL"

echo
echo "Done!"
echo "  App:      $WEB_URL"
echo "  API docs: $API_URL/docs"
echo "  Health:   $API_URL/health/ready"
