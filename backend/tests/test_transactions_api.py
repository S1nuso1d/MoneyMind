from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.main import app
from app.models import Transaction

client = TestClient(app)


class FakeResult:
    def __init__(self, items: list[object]) -> None:
        self.items = items

    def all(self) -> list[object]:
        return self.items


class FakeSession:
    def __init__(self, *, account: object | None = None, items: list[object] | None = None):
        self.account = account
        self.items = items or []
        self.statement = None
        self.added = None
        self.deleted = None
        self.committed = False

    async def scalar(self, statement: object) -> object | None:
        self.statement = statement
        return self.account

    async def scalars(self, statement: object) -> FakeResult:
        self.statement = statement
        return FakeResult(self.items)

    def add(self, instance: object) -> None:
        self.added = instance
        if isinstance(instance, Transaction):
            instance.id = uuid4()
            if instance.occurred_at is None:
                instance.occurred_at = datetime.now(UTC)

    async def delete(self, instance: object) -> None:
        self.deleted = instance

    async def commit(self) -> None:
        self.committed = True

    async def refresh(self, instance: object) -> None:
        return None


@pytest.fixture
def user():
    return SimpleNamespace(id=uuid4(), telegram_id=12345)


def override_user(user):
    async def dependency():
        return user

    return dependency


def override_session(session):
    async def dependency():
        yield session

    return dependency


def test_list_transactions_returns_only_result_items(user) -> None:
    transaction = SimpleNamespace(
        id=uuid4(),
        account_id=uuid4(),
        kind="income",
        amount=Decimal("10.0000"),
        category="Salary",
        description=None,
        occurred_at=datetime.now(UTC),
    )
    session = FakeSession(items=[transaction])
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.get("/api/v1/transactions")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["category"] == "Salary"
    assert response.json()[0]["account_id"] == str(transaction.account_id)
    assert user.id in session.statement.compile().params.values()


def test_list_transactions_supports_pagination(user) -> None:
    session = FakeSession()
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.get("/api/v1/transactions?limit=10&offset=20")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("query", ["?limit=0", "?limit=101", "?offset=-1"])
def test_list_transactions_rejects_invalid_pagination(query: str, user) -> None:
    app.dependency_overrides[get_current_telegram_user] = override_user(user)

    try:
        response = client.get(f"/api/v1/transactions{query}")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_create_transaction_persists_income(user) -> None:
    account = SimpleNamespace(id=uuid4(), currency="EUR")
    session = FakeSession(account=account)
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.post(
            "/api/v1/transactions",
            json={
                "account_id": str(account.id),
                "kind": "income",
                "amount": "125.50",
                "category": "Salary",
                "description": "Monthly payment",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert Decimal(response.json()["amount"]) == Decimal("125.50")
    assert session.committed is True
    assert session.added.account_id == account.id
    assert session.added.kind == "income"
    assert user.id in session.statement.compile().params.values()
    assert account.id in session.statement.compile().params.values()


def test_create_transaction_rejects_amount_beyond_currency_precision(user) -> None:
    account = SimpleNamespace(id=uuid4(), currency="JPY")
    session = FakeSession(account=account)
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.post(
            "/api/v1/transactions",
            json={"account_id": str(account.id), "kind": "expense", "amount": "125.50"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert "JPY supports at most 0 decimal places" in response.json()["detail"]
    assert session.committed is False


def test_create_transaction_returns_not_found_for_unowned_account(user) -> None:
    session = FakeSession()
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.post(
            "/api/v1/transactions",
            json={
                "account_id": str(uuid4()),
                "kind": "expense",
                "amount": "12.00",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    assert session.committed is False


@pytest.mark.parametrize(
    "payload",
    [
        {"kind": "transfer", "amount": "10", "account_id": str(uuid4())},
        {"kind": "expense", "amount": "0", "account_id": str(uuid4())},
        {"kind": "expense", "amount": "-1", "account_id": str(uuid4())},
        {"kind": "expense", "amount": "1.12345", "account_id": str(uuid4())},
        {"kind": "expense", "amount": "NaN", "account_id": str(uuid4())},
        {"kind": "expense", "amount": "1"},
    ],
)
def test_create_transaction_rejects_invalid_payload(payload: dict[str, str], user) -> None:
    app.dependency_overrides[get_current_telegram_user] = override_user(user)

    try:
        response = client.post("/api/v1/transactions", json=payload)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_create_transaction_accepts_explicit_occurrence_time(user) -> None:
    account = SimpleNamespace(id=uuid4(), currency="EUR")
    session = FakeSession(account=account)
    occurred_at = "2026-12-01T10:30:00Z"
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.post(
            "/api/v1/transactions",
            json={
                "account_id": str(account.id),
                "kind": "expense",
                "amount": "18.25",
                "category": "Food",
                "occurred_at": occurred_at,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert response.json()["kind"] == "expense"
    assert session.added.occurred_at.isoformat() == "2026-12-01T10:30:00+00:00"



def make_transaction(currency: str = "EUR"):
    return SimpleNamespace(
        id=uuid4(),
        account_id=uuid4(),
        kind="expense",
        amount=Decimal("45.0000"),
        category="Food",
        description="Groceries",
        occurred_at=datetime(2026, 12, 1, 10, 30, tzinfo=UTC),
        account=SimpleNamespace(currency=currency),
    )


def test_update_transaction_changes_only_provided_fields(user) -> None:
    transaction = make_transaction()
    session = FakeSession(account=transaction)
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.patch(
            f"/api/v1/transactions/{transaction.id}",
            json={"amount": "52.75", "description": "Weekly groceries"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert Decimal(response.json()["amount"]) == Decimal("52.75")
    assert response.json()["description"] == "Weekly groceries"
    assert response.json()["category"] == "Food"
    assert transaction.kind == "expense"
    assert session.committed is True
    assert user.id in session.statement.compile().params.values()
    assert transaction.id in session.statement.compile().params.values()


def test_update_transaction_rejects_amount_beyond_currency_precision(user) -> None:
    transaction = make_transaction("JPY")
    session = FakeSession(account=transaction)
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.patch(
            f"/api/v1/transactions/{transaction.id}",
            json={"amount": "125.50"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert "JPY supports at most 0 decimal places" in response.json()["detail"]
    assert session.committed is False


def test_update_transaction_returns_not_found_for_unowned_transaction(user) -> None:
    session = FakeSession()
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.patch(
            f"/api/v1/transactions/{uuid4()}",
            json={"amount": "12.00"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    assert session.committed is False


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"amount": None},
        {"amount": "0"},
        {"amount": "-1"},
        {"amount": "1.12345"},
        {"kind": "transfer"},
        {"kind": None},
        {"occurred_at": None},
    ],
)
def test_update_transaction_rejects_invalid_payload(payload: dict[str, object], user) -> None:
    app.dependency_overrides[get_current_telegram_user] = override_user(user)

    try:
        response = client.patch(f"/api/v1/transactions/{uuid4()}", json=payload)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_update_transaction_can_clear_optional_text_fields(user) -> None:
    transaction = make_transaction()
    session = FakeSession(account=transaction)
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.patch(
            f"/api/v1/transactions/{transaction.id}",
            json={"category": None, "description": None},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["category"] is None
    assert response.json()["description"] is None


def test_delete_transaction_returns_no_content(user) -> None:
    transaction = make_transaction()
    session = FakeSession(account=transaction)
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.delete(f"/api/v1/transactions/{transaction.id}")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 204
    assert response.content == b""
    assert session.deleted is transaction
    assert session.committed is True
    assert user.id in session.statement.compile().params.values()
    assert transaction.id in session.statement.compile().params.values()


def test_delete_transaction_returns_not_found_for_unowned_transaction(user) -> None:
    session = FakeSession()
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.delete(f"/api/v1/transactions/{uuid4()}")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    assert session.deleted is None
    assert session.committed is False


def test_list_transactions_applies_all_supported_filters(user) -> None:
    account_id = uuid4()
    date_from = "2026-12-01T00:00:00Z"
    date_to = "2026-12-31T23:59:59Z"
    session = FakeSession()
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)

    try:
        response = client.get(
            "/api/v1/transactions",
            params={
                "account_id": str(account_id),
                "kind": "expense",
                "category": "Food",
                "date_from": date_from,
                "date_to": date_to,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    parameters = session.statement.compile().params.values()
    assert user.id in parameters
    assert account_id in parameters
    assert "expense" in parameters
    assert "Food" in parameters
    assert datetime(2026, 12, 1, tzinfo=UTC) in parameters
    assert datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC) in parameters


def test_list_transactions_rejects_reversed_date_range(user) -> None:
    app.dependency_overrides[get_current_telegram_user] = override_user(user)

    try:
        response = client.get(
            "/api/v1/transactions",
            params={
                "date_from": "2026-12-31T00:00:00Z",
                "date_to": "2026-12-01T00:00:00Z",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert response.json()["detail"] == "date_from must be earlier than or equal to date_to."


@pytest.mark.parametrize(
    "query",
    [
        "?kind=transfer",
        "?category=",
        f"?category={'x' * 81}",
        "?date_from=not-a-date",
    ],
)
def test_list_transactions_rejects_invalid_filters(query: str, user) -> None:
    app.dependency_overrides[get_current_telegram_user] = override_user(user)

    try:
        response = client.get(f"/api/v1/transactions{query}")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_list_transactions_rejects_timezone_naive_date_filter(user) -> None:
    app.dependency_overrides[get_current_telegram_user] = override_user(user)

    try:
        response = client.get(
            "/api/v1/transactions",
            params={"date_from": "2026-12-01T00:00:00"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert response.json()["detail"] == "Date filters must include timezone information."
