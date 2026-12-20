import os

# Default for running pytest on the host against a local PostgreSQL; the
# `tests` compose service and CI override it.
os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://ambulink_test@localhost:5432/ambulink_test"
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:  # runs the lifespan (creates tables)
        yield test_client


@pytest.fixture(autouse=True)
def clean_database(client):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE ambulances"))
    yield


@pytest.fixture
def ambulance(client):
    response = client.post("/ambulances", json={"id": "AMB-0001"})
    assert response.status_code == 201
    return response.json()
