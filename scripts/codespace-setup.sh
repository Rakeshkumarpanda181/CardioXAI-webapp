#!/usr/bin/env bash
# One-time setup inside a GitHub Codespace (runs automatically when the codespace is created).
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== Installing Python packages (CPU PyTorch first) =="
pip install -q --index-url https://download.pytorch.org/whl/cpu torch==2.15.0
pip install -q -r backend/requirements.txt
echo "== Caching the TabICLv2 checkpoint =="
python -c "import numpy as np; from tabicl import TabICLClassifier; X=np.random.rand(64,4); y=(X[:,0]>.5).astype(int); TabICLClassifier(n_estimators=1, device='cpu').fit(X,y).predict_proba(X[:2]); print('TabICLv2 ready')" || echo "TabICLv2 will download at start-up"
echo "== Building the web frontend =="
(cd frontend && npm ci --no-audit --no-fund && VITE_API_URL= npm run build)
echo "Setup finished. Start the app with:  bash scripts/start-app.sh"
