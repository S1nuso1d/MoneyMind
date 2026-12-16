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
    def __init__(self, items: list[object], scalar_values=()) -> None:
        self.items = items
        self.scalar_values = list(scalar_values)
        self.statement = None
        self.added = None
        self.committed = False

    async def scalars(self, statement: object) -> FakeResult:
        self.statement = statement
        return FakeResult(self.items)

    async def scalar(self, statement: object):
        return self.scalar_values.pop(0) if self.scalar_values else None

    def add(self, instance: object) -> None:
        self.added = instance

    async def commit(self) -> None:
        self.committed = True

    async def refresh(self, instance: object) -> None:
        return None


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



def test_create_first_account_sets_display_currency() -> None:
    user = SimpleNamespace(id=uuid4(), telegram_id=12345, display_currency="RUB")
    session = FakeSession([], scalar_values=[None, None])
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.post(
            "/api/v1/accounts",
            json={"name": "Основной", "currency": "EUR", "opening_balance": "125.00"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert user.display_currency == "EUR"
    assert session.added.currency == "EUR"
    assert session.committed is True


def test_create_account_rejects_opening_balance_beyond_currency_precision() -> None:
    user = SimpleNamespace(id=uuid4(), telegram_id=12345, display_currency="RUB")
    app.dependency_overrides[get_current_telegram_user] = override_user(user)

    try:
        response = client.post(
            "/api/v1/accounts",
            json={"name": "JPY cash", "currency": "JPY", "opening_balance": "100.50"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert "JPY supports at most 0 decimal places" in str(response.json()["detail"])


def test_creating_additional_account_preserves_display_currency() -> None:
    user = SimpleNamespace(id=uuid4(), telegram_id=12345, display_currency="EUR")
    session = FakeSession([], scalar_values=[None, uuid4()])
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.post(
            "/api/v1/accounts",
            json={"name": "Savings", "currency": "USD", "opening_balance": "0"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert user.display_currency == "EUR"
