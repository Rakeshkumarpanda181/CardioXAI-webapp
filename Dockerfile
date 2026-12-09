# One container: React frontend + FastAPI backend + model.
# Works on Hugging Face Spaces (Docker), any cloud VM, or a hospital computer.

# ---- 1. build the React app ----------------------------------------------
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# empty VITE_API_URL = call the API on the same origin
RUN VITE_API_URL= npm run build

# ---- 2. Python runtime ------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces run as user 1000
RUN useradd -m -u 1000 app
WORKDIR /home/app/code

# CPU-only PyTorch first (much smaller than the CUDA build)
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.15.0
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

# Bake the TabICLv2 checkpoint into the image so cold starts do not download it
ENV HF_HOME=/home/app/.cache/huggingface
RUN python -c "import numpy as np; from tabicl import TabICLClassifier; X=np.random.rand(64,4); y=(X[:,0]>.5).astype(int); TabICLClassifier(n_estimators=1, device='cpu').fit(X,y).predict_proba(X[:2]); print('TabICLv2 checkpoint cached')" \
    || echo "TabICLv2 checkpoint not pre-cached; it will download at start-up"

COPY cvdxai/ cvdxai/
COPY backend/ backend/
COPY --from=web /web/dist frontend/dist
# Demo artifacts are only a fallback; production sets HF_MODEL_REPO instead.
COPY artifacts/demo-v1/ artifacts/demo-v1/
RUN chown -R app:app /home/app

USER app
ENV HOME=/home/app \
    HF_HOME=/home/app/.cache/huggingface \
    FRONTEND_DIST=/home/app/code/frontend/dist \
    MODEL_DIR=/home/app/code/artifacts/demo-v1 \
    PORT=7860
WORKDIR /home/app/code/backend
EXPOSE 7860
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 1"]
