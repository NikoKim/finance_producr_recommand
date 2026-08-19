from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

TEST_DIR = Path(tempfile.mkdtemp(prefix="rental-recommendation-tests-"))
os.environ["RM_NBB_DATABASE"] = str(TEST_DIR / "test.sqlite3")
os.environ["RM_NBB_MODEL_DIR"] = str(TEST_DIR / "models")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_database_path  # noqa: E402
from app.db import initialize_database  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_database  # noqa: E402


@pytest.fixture(scope="session")
def client():
    get_database_path().unlink(missing_ok=True)
    initialize_database()
    seed_database(120)
    with TestClient(app) as test_client:
        yield test_client


def _login(client, username: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


@pytest.fixture(scope="session")
def admin_headers(client) -> dict[str, str]:
    return _login(client, "admin", "admin123")


@pytest.fixture(scope="session")
def rm_headers(client) -> dict[str, str]:
    return _login(client, "linxiaoyu", "demo123")
