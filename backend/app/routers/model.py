from fastapi import APIRouter

from ..services.model_service import model_service

router = APIRouter(prefix="/api/model", tags=["model"])


@router.get("/schema")
def schema():
    """The 22 questions, their groups, options and ranges (drives the web form)."""
    return model_service.schema()


@router.get("/info")
def info():
    """Model card: data, metrics from the hold-out test set, fairness and limitations."""
    m = model_service.manifest
    return {
        "ready": model_service.ready,
        "error": model_service.error,
        "name": m.get("name"),
        "version": m.get("version"),
        "created": m.get("created"),
        "data_source": m.get("data_source"),
        "demo": m.get("demo", True),
        "n_train": m.get("n_train"),
        "n_test": m.get("n_test"),
        "prevalence_train": m.get("prevalence_train"),
        "threshold": m.get("threshold"),
        "models": m.get("models", []),
        "model_labels": m.get("model_labels", {}),
        "metrics": m.get("metrics", {}),
        "fairness": m.get("fairness", {}),
        "attention_mean": m.get("attention_mean", {}),
        "limitations": m.get("limitations", []),
    }
