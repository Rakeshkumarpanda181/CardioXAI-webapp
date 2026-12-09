#!/usr/bin/env bash
# Deploy CardioXAI to Google Cloud Run from Cloud Shell:
#   git clone https://github.com/Rakeshkumarpanda181/CardioXAI-webapp.git && cd CardioXAI-webapp
#   bash deploy/cloudrun.sh
# The script asks for the secrets (input hidden), builds the Docker image with Cloud Build
# and deploys one Cloud Run service. Run it again to redeploy after code changes.
set -euo pipefail

REGION="${REGION:-asia-south1}"          # Mumbai
SERVICE="${SERVICE:-cardioxai}"
HF_MODEL_REPO="${HF_MODEL_REPO:-ramkiran123/cvd-xai-models}"
HF_MODEL_VERSION="${HF_MODEL_VERSION:-v1.0}"

PROJECT="$(gcloud config get-value project 2>/dev/null)"
if [ -z "$PROJECT" ]; then
  echo "No Google Cloud project selected. Run: gcloud config set project YOUR_PROJECT_ID"; exit 1
fi
echo "Project: $PROJECT · Region: $REGION · Service: $SERVICE"

echo "Enabling Cloud Run, Cloud Build and Artifact Registry (first time takes a minute)…"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com --quiet
gcloud config set builds/timeout 3600 --quiet >/dev/null

ENVFILE="$(mktemp)"; chmod 600 "$ENVFILE"; trap 'rm -f "$ENVFILE"' EXIT
if gcloud run services describe "$SERVICE" --region "$REGION" >/dev/null 2>&1 && [ "${RESET_SECRETS:-0}" != "1" ]; then
  echo "Service exists: keeping its current secrets (set RESET_SECRETS=1 to enter them again)."
  EXTRA=()
else
  read -rsp "Supabase DATABASE_URL (session pooler URI with password): " DATABASE_URL; echo
  read -rp  "Admin email: " ADMIN_EMAIL
  read -rsp "Admin password (8+ characters): " ADMIN_PASSWORD; echo
  read -rp  "Admin name (e.g. S. R. Kiran Duvvuri): " ADMIN_NAME
  read -rsp "Hugging Face READ token (hf_…): " HF_TOKEN; echo
  export DATABASE_URL ADMIN_EMAIL ADMIN_PASSWORD ADMIN_NAME HF_TOKEN HF_MODEL_REPO HF_MODEL_VERSION
  python3 - "$ENVFILE" <<'PY'
import json, os, secrets, sys
env = {k: os.environ[k] for k in ("DATABASE_URL", "ADMIN_EMAIL", "ADMIN_PASSWORD", "ADMIN_NAME", "HF_TOKEN",
                                  "HF_MODEL_REPO", "HF_MODEL_VERSION")}
for k in ("DATABASE_URL", "ADMIN_EMAIL", "ADMIN_PASSWORD", "HF_TOKEN"):
    if not env[k].strip():
        sys.exit(f"{k} is empty")
if len(env["ADMIN_PASSWORD"]) < 8:
    sys.exit("Admin password must have at least 8 characters")
env.update(ENVIRONMENT="production", JWT_SECRET=secrets.token_urlsafe(48), SHAP_NSAMPLES="200")
json.dump(env, open(sys.argv[1], "w"))   # JSON is valid YAML for --env-vars-file
PY
  EXTRA=(--env-vars-file "$ENVFILE")
fi

echo "Building and deploying (about 15–25 minutes the first time)…"
gcloud run deploy "$SERVICE" \
  --source . \
  --region "$REGION" \
  --allow-unauthenticated \
  --cpu 2 --memory 8Gi \
  --no-cpu-throttling \
  --min-instances 0 --max-instances 2 \
  --concurrency 10 --timeout 300 \
  "${EXTRA[@]}" \
  --quiet

URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)')"
echo
echo "Deployed: $URL"
echo "Health:   $URL/api/health   (model_ready becomes true about 1–2 minutes after the first visit)"
