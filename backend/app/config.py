from __future__ import annotations

import os
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

BACKEND_DIR = Path(__file__).resolve().parents[1]


@lru_cache
def get_settings() -> dict:
    config_path = Path(os.getenv("RM_NBB_CONFIG", BACKEND_DIR / "config" / "settings.yaml"))
    with config_path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def get_database_path() -> Path:
    configured = os.getenv("RM_NBB_DATABASE")
    path = Path(configured) if configured else BACKEND_DIR / "data" / "rm_nbb.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_model_dir() -> Path:
    path = Path(os.getenv("RM_NBB_MODEL_DIR", BACKEND_DIR / "models"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_business_date() -> date:
    """Return the clock used by all demo business rules and date labels."""
    value = os.getenv("RM_NBB_DEMO_DATE") or get_settings()["app"].get("demo_date")
    return date.fromisoformat(value) if value else date.today()
