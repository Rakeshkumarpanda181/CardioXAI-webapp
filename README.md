---
title: CardioXAI
emoji: 🫀
colorFrom: blue
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# CardioXAI – explainable early heart disease screening

A web application for **PhD Objective 4**: interpretable, transparent and reliable
cardiovascular disease prediction with explainable AI, built for clinical validation.

It serves the framework from *Hybrid TabICLv2–TabM Deep Learning with Attention-Based
Ensemble Stacking and DiCE Explainability for Early Heart Disease Prediction*
(S. R. Kiran Duvvuri, Shrija Madhu, M. Vamsikrishna).

| What the doctor gets | How |
| --- | --- |
| Risk of coronary heart disease / MI from 22 low-cost questions | TabICLv2, TabM, hybrid TabICLv2–TabM, XGBoost, LightGBM, CatBoost → attention meta-learner |
| Which model was trusted for this patient | Patient-specific attention weights |
| Which factors moved the risk | SHAP (KernelExplainer on the full stack) |
| How far to trust the explanation | Reliability score: SHAP vs LIME top-5 agreement |
| How certain the risk is | Local calibration interval (observed rate among similar-risk validation patients, Wilson 90%) + base-model disagreement + unusual-input check |
| What could lower the risk | Constrained DiCE counterfactuals (healthy direction only), re-scored by the full stack |
| Text for the patient | English, Telugu, Odia (draft translations) |
| Evidence for the study | Doctor trust/usefulness ratings, confirmed diagnoses, live AUROC/recall, fairness by sex and age, CSV export, PDF report |

> Decision support, not diagnosis. No patient name, phone, Aadhaar or hospital ID is stored.

## Repository layout

```
cvdxai/              shared ML package (features, models, stack, explanations, DiCE)
training/            train.py + kaggle_train.ipynb (run on a GPU)
backend/             FastAPI API (auth, predictions, explanations, feedback, admin, PDF)
frontend/            React + Vite + Tailwind web app
artifacts/demo-v1/   small demo model trained on SYNTHETIC data (for tests only)
Dockerfile           one container: frontend + API + model (Hugging Face Spaces, cloud, hospital PC)
docs/DEPLOYMENT.md   step-by-step online deployment
```

## Run locally (5 minutes)

```bash
# 1. backend
cd backend
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.15.0
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000      # API docs: http://localhost:8000/docs

# 2. frontend (new terminal)
cd frontend
npm install
npm run dev                                     # http://localhost:5173
```

Sign in with `admin@cardioxai.local` / `ChangeMe-123` (development defaults; change them in production).
The demo model loads automatically. Use **New assessment → Fill sample patient** for a first run.

Tests: `cd backend && pytest -q` (full flow: login, prediction, SHAP/LIME, DiCE, feedback, PDF, admin stats).

## Train the real model

Open `training/kaggle_train.ipynb` on Kaggle (GPU T4, internet on) and run all cells, or:

```bash
python training/train.py --data LLCP2024.XPT --device cuda --out artifacts/v1.0 --upload-hf <hf-user>/cvd-xai-models
```

Check the BRFSS 2024 variable names in `cvdxai/features.py` against the codebook first; the script stops with a
clear message if one is missing.

## Deploy online

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): Hugging Face Space (Docker) + Supabase PostgreSQL + model on the
Hugging Face Hub; optional Vercel frontend.
