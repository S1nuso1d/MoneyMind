from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.db.session import get_db_session
from app.main import app, engine

client = TestClient(app)


class FakeSession:
    def __init__(self, error: SQLAlchemyError | None = None) -> None:
        self.error = error

    async def execute(self, statement: object) -> None:
        if self.error is not None:
            raise self.error


def override_db_session(session: FakeSession):
    async def dependency():
        yield session

    return dependency


def test_root_returns_api_information() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["name"] == settings.app_name
    assert response.json()["status"] == "running"


def test_root_uses_configured_app_name(monkeypatch) -> None:
    monkeypatch.setattr(settings, "app_name", "MoneyMind Test API")

    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["name"] == "MoneyMind Test API"


def test_liveness_endpoint_returns_ok() -> None:
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_endpoint_returns_ok_when_database_is_available() -> None:
    app.dependency_overrides[get_db_session] = override_db_session(FakeSession())

    try:
        response = client.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_readiness_endpoint_returns_503_when_database_is_unavailable() -> None:
    session = FakeSession(error=SQLAlchemyError("database unavailable"))
    app.dependency_overrides[get_db_session] = override_db_session(session)

    try:
        response = client.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable"}


def test_lifespan_disposes_database_engine(monkeypatch) -> None:
    dispose = AsyncMock()
    monkeypatch.setattr(type(engine), "dispose", dispose)

    with TestClient(app):
        pass

    dispose.assert_awaited_once()
