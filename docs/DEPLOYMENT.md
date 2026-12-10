# Online deployment – step by step

Target setup (all free tiers):

| Part | Service |
| --- | --- |
| Code | GitHub repo `cvd-prediction-webapp` |
| Training | Kaggle notebook with a T4 GPU |
| Trained model files | Private Hugging Face **model** repo, e.g. `your-user/cvd-xai-models` |
| Web app (frontend + API in one container) | Hugging Face **Space**, Docker SDK |
| Database | Supabase PostgreSQL (region Mumbai, `ap-south-1`) |
| Optional separate frontend | Vercel |

Secrets (tokens, passwords, database URL) are typed only into the settings pages of these services.
Never commit them, never paste them into chats or documents.

---

## 1. GitHub

1. Create an empty repo `cvd-prediction-webapp` (private is fine).
2. On your laptop, in this folder:
   ```bash
   git init && git add . && git commit -m "CardioXAI v1"
   git branch -M main
   git remote add origin https://github.com/<you>/cvd-prediction-webapp.git
   git push -u origin main
   ```
3. The CI workflow (`.github/workflows/ci.yml`) runs the backend tests and the frontend build on every push.

## 2. Hugging Face account and tokens

1. Sign up at huggingface.co.
2. **Settings → Access Tokens**: create
   * a **write** token (for Kaggle, to upload the model),
   * a **read** token (for the Space, to download the model).
3. Create a **private model repo**: *New → Model* → `cvd-xai-models`.

## 3. Train on Kaggle

1. kaggle.com → *Create → New Notebook* → *File → Import Notebook* → `training/kaggle_train.ipynb`.
2. *Settings*: Accelerator **GPU T4**, Internet **On** (phone verification needed once).
3. *Add-ons → Secrets*: `HF_TOKEN` = write token, `GITHUB_REPO` = `<you>/cvd-prediction-webapp`.
   For a private GitHub repo, use `https://<token>@github.com/...` in the clone cell or make the repo public.
4. In the first cell set `HF_MODEL_REPO = "<hf-user>/cvd-xai-models"`.
5. *Run all*. The last cells print the hold-out metrics; the model is uploaded to `cvd-xai-models/v1.0/`.

## 4. Supabase database

1. supabase.com → *New project*, region **Mumbai**, set a strong database password.
2. *Project Settings → Database → Connection string → URI*, choose the **Session pooler** string
   (works over IPv4). It looks like
   `postgresql://postgres.<ref>:<password>@aws-0-ap-south-1.pooler.supabase.com:5432/postgres`.
3. Tables are created automatically by the app on first start.
4. Free projects pause after a period without use; open the dashboard to resume it before a demo.

## 5. Hugging Face Space (the web app)

1. *New → Space*: name `cardioxai`, SDK **Docker**, hardware **CPU basic (free)**, visibility private or public.
2. Push the code to the Space (it is a git repo too):
   ```bash
   git remote add space https://huggingface.co/spaces/<hf-user>/cardioxai
   git push space main
   ```
   The `README.md` header (`sdk: docker`, `app_port: 7860`) tells Hugging Face how to run it.
3. *Settings → Variables and secrets*. Add as **secrets**:
   | Name | Value |
   | --- | --- |
   | `DATABASE_URL` | Supabase session-pooler URI |
   | `JWT_SECRET` | output of `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `ADMIN_EMAIL` | your email |
   | `ADMIN_PASSWORD` | a strong password |
   | `HF_TOKEN` | the **read** token |

   and as **variables**: `ENVIRONMENT=production`, `HF_MODEL_REPO=<hf-user>/cvd-xai-models`,
   `HF_MODEL_VERSION=v1.0`, `ADMIN_NAME=<your name>`.
4. The Space builds (about 10 minutes the first time), downloads the model and the TabICLv2 checkpoint,
   and serves the app at `https://<hf-user>-cardioxai.hf.space`. Check `…/api/health` → `model_ready: true`.
5. Sign in as the admin, open **Admin → Doctor accounts** and create the doctors' accounts.

Notes
* Without `HF_MODEL_REPO` the Space runs the synthetic demo model and every page says so.
* Free Spaces sleep when unused; the first visit after that takes a minute. Open the app before a demo.
* The container's own disk is temporary: always use Supabase (`DATABASE_URL`) online, never SQLite.
* Speed on the free CPU: the risk itself returns in seconds; SHAP, LIME and DiCE run in the background and the page
  fills in when they finish. If they take too long with TabICLv2, try in this order: `SHAP_NSAMPLES=150`,
  `TABICL_KV_CACHE=1` (reuses the context; needs more memory), and finally `EXPLAIN_MODEL=surrogate`
  (SHAP/LIME on the LightGBM base model; say so in the thesis). `DICE_SURROGATE=auto` already searches with
  LightGBM and re-scores every counterfactual with the full stack.

## 6. Optional: frontend on Vercel

The Space already serves the frontend. To use Vercel as well:
1. vercel.com → *Add New → Project* → import the GitHub repo, **Root directory** `frontend`.
2. Environment variable `VITE_API_URL = https://<hf-user>-cardioxai.hf.space`.
3. In the Space add the variable `CORS_ORIGINS = ["https://<your-app>.vercel.app"]` and restart it.

## 7. Before the hospital study

* Ethics committee (IEC) approval and written patient consent; follow the DPDP Act 2023.
* Train doctors for 15 minutes with **Fill sample patient**.
* Map each hospital record field to the 22 survey questions in a one-page guide.
* Ask a native speaker to check the Telugu and Odia patient texts (`cvdxai/explain.py`).
* Export **Admin → Export anonymised CSV** for the analysis (AUROC with CIs, calibration, trust, SUS).

---

## Google Cloud Run (chosen host)

Cloud Run builds the same Docker image and runs it only while it is used (scales to zero).

1. **Google Cloud account:** console.cloud.google.com → *Start free* (free trial credit; a card is needed for
   verification).
2. **Project:** top bar → *Select a project → New project* → name `cardioxai` → *Create*, then select it.
3. **Cloud Shell:** click the terminal icon (top right, "Activate Cloud Shell"). In the terminal:
   ```bash
   git clone https://github.com/Rakeshkumarpanda181/CardioXAI-webapp.git
   cd CardioXAI-webapp
   bash deploy/cloudrun.sh
   ```
   The script enables the needed services, asks for the Supabase `DATABASE_URL`, the admin email/password/name and
   the Hugging Face **Read** token (typing is hidden), creates a random `JWT_SECRET`, builds the image with Cloud
   Build and deploys the service `cardioxai` in Mumbai (`asia-south1`) with 2 vCPU and 8 GiB memory.
4. At the end it prints the app URL (`https://cardioxai-….run.app`). Open it; the first visit after a pause takes
   about 1–2 minutes while the model loads (the header shows "Model loading", then "Model v1.0 ready").

Redeploy after a code change: in Cloud Shell `cd CardioXAI-webapp && git pull && bash deploy/cloudrun.sh`
(existing secrets are kept; `RESET_SECRETS=1 bash deploy/cloudrun.sh` asks for them again).

Cost: Cloud Run's free tier covers light use; image storage (≈2–3 GB in Artifact Registry) and build minutes are
small and come out of the trial credit. Set a budget alert: *Billing → Budgets & alerts → Create budget* (e.g. ₹500).

---

## GitHub Codespaces (free, no payment card)

The app runs in a GitHub cloud machine (4 cores, 16 GB) started from the repository. Free personal accounts get
120 core-hours a month, which is about 30 hours on this machine. The app is not online 24/7: start it for a demo
or a study session; the codespace stops itself after a period without activity.

1. **Secrets, once:** GitHub → your profile → *Settings → Codespaces → Codespaces secrets → New secret*, with
   repository access to `CardioXAI-webapp`: `DATABASE_URL`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `HF_TOKEN`
   (Hugging Face **Read** token). The codespace creation page also lists them.
2. **Create the codespace:** repository page → green **Code** button → **Codespaces** tab → **Create codespace on
   main**. The first setup installs everything (about 10–15 minutes).
3. **Start the app:** in the codespace terminal run `bash scripts/start-app.sh`. It prints the public link
   (`https://<codespace-name>-8000.app.github.dev`); the model is ready 1–2 minutes later.
4. **Next time:** github.com/codespaces → open the same codespace → `bash scripts/start-app.sh` (starts in about a
   minute). Stop it from github.com/codespaces when finished to save hours.

