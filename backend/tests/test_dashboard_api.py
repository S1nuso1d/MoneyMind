from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.main import app

client = TestClient(app)


class FakeResult:
    def __init__(self, rows: list[tuple[object, ...]]) -> None:
        self.rows = rows

    def all(self) -> list[tuple[object, ...]]:
        return self.rows


class FakeSession:
    def __init__(self, rows: list[tuple[object, ...]]) -> None:
        self.rows = rows
        self.statement = None

    async def execute(self, statement: object) -> FakeResult:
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


def test_dashboard_summary_calculates_balance_and_month_totals() -> None:
    user = SimpleNamespace(id=uuid4(), telegram_id=12345)
    account_id = uuid4()
    session = FakeSession(
        [
            (
                account_id,
                "Main",
                "EUR",
                Decimal("100.00"),
                Decimal("500.00"),
                Decimal("125.00"),
                Decimal("200.00"),
                Decimal("75.00"),
                8,
            )
        ]
    )
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.get("/api/v1/dashboard/summary")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    account = response.json()["accounts"][0]
    assert account["account_id"] == str(account_id)
    assert account["current_balance"] == "475.00"
    assert account["income_this_month"] == "200.00"
    assert account["expenses_this_month"] == "75.00"
    assert account["transactions_count"] == 8
    assert user.id in session.statement.compile().params.values()


def test_dashboard_summary_returns_empty_accounts_list() -> None:
    user = SimpleNamespace(id=uuid4(), telegram_id=12345)
    session = FakeSession([])
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.get("/api/v1/dashboard/summary")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"accounts": []}
