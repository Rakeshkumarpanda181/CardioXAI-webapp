#!/usr/bin/env bash
# Start CardioXAI (frontend + API + trained model) on port 8000.
# In a Codespace the secrets come from your Codespaces secrets; anything missing is asked for here.
set -euo pipefail
cd "$(dirname "$0")/.."

ask() {  # ask NAME "prompt" [secret]
  local name="$1" prompt="$2" secret="${3:-}"
  if [ -z "${!name:-}" ]; then
    if [ -n "$secret" ]; then read -rsp "$prompt: " val; echo; else read -rp "$prompt: " val; fi
    export "$name=$val"
  fi
}
ask DATABASE_URL "Supabase DATABASE_URL (session pooler URI with password)" secret
ask ADMIN_EMAIL "Admin email"
ask ADMIN_PASSWORD "Admin password (8+ characters)" secret
ask HF_TOKEN "Hugging Face READ token" secret

# A JWT secret that stays the same across restarts (kept outside the repository)
JWT_FILE="$HOME/.cardioxai_jwt_secret"
[ -s "$JWT_FILE" ] || "$(command -v python || command -v python3)" -c "import secrets; print(secrets.token_urlsafe(48))" > "$JWT_FILE"
chmod 600 "$JWT_FILE"
export JWT_SECRET="$(cat "$JWT_FILE")"

export ENVIRONMENT=production
export ADMIN_NAME="${ADMIN_NAME:-S. R. Kiran Duvvuri}"
export HF_MODEL_REPO="${HF_MODEL_REPO:-ramkiran123/cvd-xai-models}"
export HF_MODEL_VERSION="${HF_MODEL_VERSION:-v1.0}"
export FRONTEND_DIST="$PWD/frontend/dist"
export SHAP_NSAMPLES="${SHAP_NSAMPLES:-200}"

[ -f frontend/dist/index.html ] || { echo "Frontend not built yet: run  bash scripts/codespace-setup.sh"; exit 1; }

if [ -n "${CODESPACE_NAME:-}" ]; then
  # make the app reachable by anyone with the link (the app has its own login)
  gh codespace ports visibility 8000:public -c "$CODESPACE_NAME" >/dev/null 2>&1 || true
  echo
  echo "App link:  https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
  echo "(the model needs 1–2 minutes to load after start; the header then shows 'Model v1.0 ready')"
  echo
fi
cd backend
PY=$(command -v python || command -v python3)
exec "$PY" -m uvicorn app.main:app --host 0.0.0.0 --port 8000
