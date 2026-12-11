from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.config import ROOT, Settings
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path):
    database_url = f"sqlite+aiosqlite:///{tmp_path / 'test.sqlite3'}"
    migrations = Config(str(ROOT / "alembic.ini"))
    migrations.attributes["database_url"] = database_url
    command.upgrade(migrations, "head")
    app = create_app(Settings(database_url=database_url, jwt_secret="test-key-for-local-fixtures-only-123456789"))
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def login_as(client: TestClient):
    def authenticate(username: str) -> dict[str, str]:
        credentials = {"username": username, "password": "pass-for-testing"}
        registered = client.post("/auth/register", json=credentials)
        assert registered.status_code == 201
        assert registered.json() == {"id": registered.json()["id"], "username": username}
        response = client.post("/auth/login", json=credentials)
        assert response.status_code == 200
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    return authenticate


@pytest.fixture
def headers(login_as) -> dict[str, str]:
    return login_as("student")
