"""CardioXAI API – explainable early heart disease screening (PhD Objective 4)."""
import logging
import mimetypes
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .config import get_settings
from .db import Doctor, SessionLocal, init_db
from .routers import admin, auth, model, predictions
from .security import hash_password
from .services.model_service import model_service

mimetypes.add_type("application/manifest+json", ".webmanifest")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("cardioxai")
settings = get_settings()


def bootstrap_admin():
    db = SessionLocal()
    try:
        if not db.scalar(select(Doctor).limit(1)):
            db.add(Doctor(name=settings.admin_name, email=settings.admin_email.lower(), role="admin",
                          password_hash=hash_password(settings.admin_password)))
            db.commit()
            log.info("created first admin account %s", settings.admin_email)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.environment == "production" and (settings.jwt_secret.startswith("dev-")
                                                 or settings.admin_password == "ChangeMe-123"):
        raise RuntimeError("Set JWT_SECRET and ADMIN_PASSWORD before running in production")
    init_db()
    bootstrap_admin()
    # load the model in the background so the server answers health checks at once
    def _start():
        model_service.load()
        if model_service.ready:
            try:
                model_service.full_stack_affordable()  # measure once now, not during a doctor's request
            except Exception:
                logging.getLogger("cardioxai").exception("full-stack timing failed")
        from .routers.predictions import resume_unfinished
        try:
            resume_unfinished()
        except Exception:
            logging.getLogger("cardioxai").exception("could not resume unfinished explanations")

    threading.Thread(target=_start, daemon=True).start()
    yield


app = FastAPI(
    title="CardioXAI API",
    version="1.0.0",
    description="Explainable early heart disease screening with a hybrid TabICLv2–TabM attention stack, "
                "SHAP/LIME explanations, reliability scores and DiCE counterfactuals. Decision support, not diagnosis.",
    lifespan=lifespan,
    docs_url=None if settings.environment == "production" else "/docs",
    redoc_url=None if settings.environment == "production" else "/redoc",
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request, call_next):
    resp = await call_next(request)
    h = resp.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    # Only this site may run scripts; the Hugging Face page may frame the Space.
    h.setdefault("Content-Security-Policy",
                 "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                 "font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; "
                 "frame-ancestors 'self' https://huggingface.co")
    if request.url.path.startswith("/api/"):
        h.setdefault("Cache-Control", "no-store")  # no patient results in browser or proxy caches
    return resp


for r in (auth.router, model.router, predictions.router, admin.router):
    app.include_router(r)


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok", "model_ready": model_service.ready, "model_error": model_service.error,
            "model_version": model_service.manifest.get("version")}


@app.get("/api/health/details", tags=["meta"])
def health_details():
    """Speed diagnostics and queued explanation jobs (counts only, no patient data)."""
    from sqlalchemy import func, select
    from .db import Prediction, SessionLocal
    db = SessionLocal()
    try:
        jobs = {f"{col}_{st}": n for col in ("explanation_status", "counterfactual_status")
                for st, n in db.execute(select(getattr(Prediction, col), func.count()).group_by(getattr(Prediction, col))).all()}
    finally:
        db.close()
    return {**health(), **(model_service.diagnostics() if model_service.ready else {}), "jobs": jobs}


# Optional: serve the built React app from the same container (single-URL deployment)
if settings.frontend_dist and os.path.isdir(settings.frontend_dist):
    dist = os.path.abspath(settings.frontend_dist)
    app.mount("/assets", StaticFiles(directory=os.path.join(dist, "assets")), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = os.path.join(dist, path)
        if path and os.path.isfile(f) and os.path.abspath(f).startswith(dist):
            return FileResponse(f)
        return FileResponse(os.path.join(dist, "index.html"))
