from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.main import app

client = TestClient(app)


class FakeResult:
    def __init__(self, items: list[object]) -> None:
        self.items = items

    def all(self) -> list[object]:
        return self.items


class FakeSession:
    def __init__(self, items: list[object]) -> None:
        self.items = items
        self.statement = None

    async def scalars(self, statement: object) -> FakeResult:
        self.statement = statement
        return FakeResult(self.items)


def override_user(user):
    async def dependency():
        return user

    return dependency


def override_session(session):
    async def dependency():
        yield session

    return dependency


def test_list_accounts_returns_only_account_fields_for_current_user() -> None:
    user = SimpleNamespace(id=uuid4(), telegram_id=12345)
    account = SimpleNamespace(
        id=uuid4(),
        name="Main",
        currency="EUR",
        opening_balance=Decimal("125.0000"),
    )
    session = FakeSession([account])
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.get("/api/v1/accounts")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == [
        {
            "account_id": str(account.id),
            "name": "Main",
            "currency": "EUR",
            "opening_balance": "125.0000",
        }
    ]
    assert user.id in session.statement.compile().params.values()


def test_list_accounts_returns_empty_list_when_user_has_no_accounts() -> None:
    user = SimpleNamespace(id=uuid4(), telegram_id=12345)
    session = FakeSession([])
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.get("/api/v1/accounts")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == []
