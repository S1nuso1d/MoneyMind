from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.main import app

client = TestClient(app)


class FakeSession:
    def __init__(self) -> None:
        self.committed = False
        self.refreshed = None

    async def commit(self) -> None:
        self.committed = True

    async def refresh(self, instance: object) -> None:
        self.refreshed = instance


def apply_overrides(user, session) -> None:
    async def user_dependency():
        return user

    async def session_dependency():
        yield session

    app.dependency_overrides[get_current_telegram_user] = user_dependency
    app.dependency_overrides[get_db_session] = session_dependency


def clear_overrides() -> None:
    app.dependency_overrides.clear()


def test_get_onboarding_status_returns_incomplete_for_new_user() -> None:
    user = SimpleNamespace(id=uuid4(), telegram_id=12345, onboarding_completed_at=None)
    apply_overrides(user, FakeSession())

    try:
        response = client.get("/api/v1/onboarding/status")
    finally:
        clear_overrides()

    assert response.status_code == 200
    assert response.json() == {"completed": False, "completed_at": None}


def test_complete_onboarding_persists_timestamp() -> None:
    user = SimpleNamespace(id=uuid4(), telegram_id=12345, onboarding_completed_at=None)
    session = FakeSession()
    apply_overrides(user, session)

    try:
        response = client.patch(
            "/api/v1/onboarding/status",
            json={"completed": True},
        )
    finally:
        clear_overrides()

    assert response.status_code == 200
    assert response.json()["completed"] is True
    completed_at = datetime.fromisoformat(
        response.json()["completed_at"].replace("Z", "+00:00")
    )
    assert completed_at.tzinfo is not None
    assert session.committed is True
    assert session.refreshed is user


def test_completing_onboarding_twice_preserves_original_timestamp() -> None:
    completed_at = datetime(2026, 12, 14, tzinfo=UTC)
    user = SimpleNamespace(
        id=uuid4(),
        telegram_id=12345,
        onboarding_completed_at=completed_at,
    )
    session = FakeSession()
    apply_overrides(user, session)

    try:
        response = client.patch(
            "/api/v1/onboarding/status",
            json={"completed": True},
        )
    finally:
        clear_overrides()

    assert response.status_code == 200
    returned_at = datetime.fromisoformat(
        response.json()["completed_at"].replace("Z", "+00:00")
    )
    assert response.json()["completed"] is True
    assert returned_at == completed_at


def test_reset_onboarding_allows_replaying_the_tour() -> None:
    completed_at = datetime(2026, 12, 14, tzinfo=UTC)
    user = SimpleNamespace(
        id=uuid4(),
        telegram_id=12345,
        onboarding_completed_at=completed_at,
    )
    session = FakeSession()
    apply_overrides(user, session)

    try:
        response = client.patch(
            "/api/v1/onboarding/status",
            json={"completed": False},
        )
    finally:
        clear_overrides()

    assert response.status_code == 200
    assert response.json() == {"completed": False, "completed_at": None}
    assert session.committed is True


def test_update_onboarding_status_rejects_missing_completed_field() -> None:
    user = SimpleNamespace(id=uuid4(), telegram_id=12345, onboarding_completed_at=None)
    apply_overrides(user, FakeSession())

    try:
        response = client.patch("/api/v1/onboarding/status", json={})
    finally:
        clear_overrides()

    assert response.status_code == 422
