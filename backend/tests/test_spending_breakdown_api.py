from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.main import app

client = TestClient(app)


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, rows):
        self.rows = rows
        self.statement = None

    async def execute(self, statement):
        self.statement = statement
        return FakeResult(self.rows)


def override_user(user):
    async def dependency():
        return user

    return dependency


def override_session(session):
    async def dependency():
        yield session

    return dependency


def test_spending_by_category_returns_real_account_currency_totals():
    user = SimpleNamespace(id=uuid4(), telegram_id=12345)
    account_id = uuid4()
    session = FakeSession(
        [
            (account_id, "Продукты", "RUB", Decimal("1250.00")),
            (account_id, "Без категории", "RUB", Decimal("350.00")),
        ]
    )
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.get(
            f"/api/v1/dashboard/spending-by-category?account_id={account_id}"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == [
        {
            "account_id": str(account_id),
            "category": "Продукты",
            "currency": "RUB",
            "amount": "1250.00",
        },
        {
            "account_id": str(account_id),
            "category": "Без категории",
            "currency": "RUB",
            "amount": "350.00",
        },
    ]
    params = session.statement.compile().params
    assert user.id in params.values()
    assert account_id in params.values()


def test_spending_by_category_returns_empty_list_without_expenses():
    user = SimpleNamespace(id=uuid4(), telegram_id=12345)
    session = FakeSession([])
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.get("/api/v1/dashboard/spending-by-category")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == []
    assert user.id in session.statement.compile().params.values()
