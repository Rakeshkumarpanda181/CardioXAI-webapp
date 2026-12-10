from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All settings come from environment variables (or a .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "CardioXAI"
    environment: str = "development"  # development | production

    # Database: SQLite for local work, Supabase/PostgreSQL URL in production
    database_url: str = "sqlite:///./cardioxai.db"

    # Security
    jwt_secret: str = "dev-only-change-me"
    jwt_expire_minutes: int = 12 * 60
    admin_email: str = "admin@cardioxai.local"
    admin_password: str = "ChangeMe-123"
    admin_name: str = "System admin"
    cors_origins: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Model artifacts: local folder, or downloaded from a Hugging Face model repo
    model_dir: str = "../artifacts/demo-v1"
    hf_model_repo: str = ""        # e.g. "your-user/cvd-xai-models"
    hf_model_version: str = ""     # sub-folder inside the repo, e.g. "v1.0"
    hf_token: str = ""
    device: str = "cpu"

    # Explanation settings
    shap_nsamples: int = 200
    shap_background: int = 20
    explain_model: str = "auto"    # auto | full | surrogate
    explain_budget_s: float = 60   # auto: explain the full stack only if it fits this time budget
    lime_samples: int = 600
    dice_sample_size: int = 1000
    dice_surrogate: str = "auto"   # auto | full | lightgbm | xgboost | catboost
    calibration_neighbours: int = 400

    # Serve the built React app from the same container (optional)
    frontend_dist: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
