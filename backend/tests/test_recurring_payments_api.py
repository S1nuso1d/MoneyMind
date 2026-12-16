from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import get_current_telegram_user
from app.api.routes.recurring_payments import advance_due_date
from app.db.session import get_db_session
from app.main import app

client = TestClient(app)


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows

    def first(self):
        return self.rows[0] if self.rows else None


class FakeSession:
    def __init__(self, *, scalar_values=None, execute_values=None, commit_error=None):
        self.scalar_values = list(scalar_values or [])
        self.execute_values = list(execute_values or [])
        self.commit_error = commit_error
        self.statement = None
        self.added = None
        self.deleted = None
        self.committed = False
        self.rolled_back = False

    async def scalar(self, statement):
        self.statement = statement
        return self.scalar_values.pop(0) if self.scalar_values else None

    async def execute(self, statement):
        self.statement = statement
        rows = self.execute_values.pop(0) if self.execute_values else []
        return FakeResult(rows)

    def add(self, instance):
        self.added = instance
        instance.id = uuid4()
        if hasattr(instance, "is_active"):
            instance.is_active = True

    async def delete(self, instance):
        self.deleted = instance

    async def commit(self):
        if self.commit_error:
            raise self.commit_error
        self.committed = True

    async def rollback(self):
        self.rolled_back = True

    async def refresh(self, instance):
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


def setup_overrides(user, session):
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)


def payment(account_id, *, due=None, active=True, frequency="monthly", interval=1, kind="expense"):
    return SimpleNamespace(
        id=uuid4(), user_id=uuid4(), account_id=account_id, name="Аренда",
        amount=Decimal("25000.00"), category="Жильё", kind=kind, frequency=frequency,
        interval=interval, next_due_date=due or date.today(),
        anchor_day=(due or date.today()).day, anchor_month=(due or date.today()).month,
        timezone="Europe/Moscow", is_active=active,
    )


def account(account_id=None, currency="RUB"):
    return SimpleNamespace(id=account_id or uuid4(), name="Основной", currency=currency)


def test_advance_due_date_handles_weekly_monthly_and_yearly():
    assert advance_due_date(date(2026, 12, 1), "weekly", 2) == date(2026, 12, 15)
    assert advance_due_date(date(2026, 1, 31), "monthly", 1) == date(2026, 2, 28)
    assert advance_due_date(date(2024, 2, 29), "yearly", 1) == date(2025, 2, 28)


def test_advance_due_date_preserves_original_month_and_year_anchors():
    february = advance_due_date(
        date(2026, 1, 31), "monthly", 1, anchor_day=31, anchor_month=1
    )
    march = advance_due_date(
        february, "monthly", 1, anchor_day=31, anchor_month=1
    )
    assert february == date(2026, 2, 28)
    assert march == date(2026, 3, 31)

    non_leap = advance_due_date(
        date(2024, 2, 29), "yearly", 1, anchor_day=29, anchor_month=2
    )
    leap = advance_due_date(
        non_leap, "yearly", 3, anchor_day=29, anchor_month=2
    )
    assert non_leap == date(2025, 2, 28)
    assert leap == date(2028, 2, 29)


def test_list_recurring_payments_returns_owned_rows(user):
    acc = account()
    item = payment(acc.id)
    session = FakeSession(execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.get("/api/v1/recurring-payments")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()[0]["currency"] == "RUB"
    assert response.json()[0]["name"] == "Аренда"
    assert user.id in session.statement.compile().params.values()


def test_create_recurring_payment_for_owned_account(user):
    acc = account()
    session = FakeSession(scalar_values=[acc])
    setup_overrides(user, session)
    try:
        response = client.post("/api/v1/recurring-payments", json={
            "account_id": str(acc.id), "name": "Аренда", "amount": "25000",
            "category": "Жильё", "frequency": "monthly", "interval": 1,
            "next_due_date": "2026-12-20", "timezone": "Europe/Moscow",
        })
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 201
    assert response.json()["currency"] == "RUB"
    assert session.added.user_id == user.id
    assert session.added.anchor_day == 20
    assert session.added.anchor_month == 12
    assert session.committed is True


def test_create_recurring_payment_rejects_amount_beyond_currency_precision(user):
    acc = account(currency="JPY")
    session = FakeSession(scalar_values=[acc])
    setup_overrides(user, session)
    try:
        response = client.post("/api/v1/recurring-payments", json={
            "account_id": str(acc.id), "name": "Rent", "amount": "100.50",
            "frequency": "monthly", "next_due_date": "2026-12-20",
        })
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422
    assert "JPY supports at most 0 decimal places" in response.json()["detail"]
    assert session.committed is False


def test_create_recurring_payment_rejects_unowned_account(user):
    session = FakeSession()
    setup_overrides(user, session)
    try:
        response = client.post("/api/v1/recurring-payments", json={
            "account_id": str(uuid4()), "name": "Rent", "amount": "100",
            "frequency": "monthly", "next_due_date": "2026-12-20",
        })
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 404


def test_create_recurring_payment_rejects_unknown_timezone(user):
    acc = account()
    session = FakeSession(scalar_values=[acc])
    setup_overrides(user, session)
    try:
        response = client.post("/api/v1/recurring-payments", json={
            "account_id": str(acc.id), "name": "Rent", "amount": "100",
            "frequency": "monthly", "next_due_date": "2026-12-20", "timezone": "Mars/Olympus",
        })
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422


def test_update_recurring_payment_changes_fields(user):
    acc = account()
    item = payment(acc.id)
    session = FakeSession(execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.patch(f"/api/v1/recurring-payments/{item.id}", json={
            "name": "Квартира", "amount": "27000", "is_active": False,
            "next_due_date": "2027-01-31",
        })
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["name"] == "Квартира"
    assert response.json()["is_active"] is False
    assert item.amount == Decimal("27000")
    assert item.next_due_date == date(2027, 1, 31)
    assert item.anchor_day == 31
    assert item.anchor_month == 1


def test_update_recurring_payment_rejects_amount_beyond_currency_precision(user):
    acc = account(currency="JPY")
    item = payment(acc.id)
    item.amount = Decimal("100")
    session = FakeSession(execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.patch(
            f"/api/v1/recurring-payments/{item.id}", json={"amount": "100.50"}
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422
    assert "JPY supports at most 0 decimal places" in response.json()["detail"]
    assert session.committed is False


def test_update_recurring_payment_can_change_account(user):
    old_acc, new_acc = account(), account()
    item = payment(old_acc.id)
    session = FakeSession(scalar_values=[new_acc], execute_values=[[(item, old_acc)]])
    setup_overrides(user, session)
    try:
        response = client.patch(f"/api/v1/recurring-payments/{item.id}", json={
            "account_id": str(new_acc.id), "amount": "25000",
        })
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["account_id"] == str(new_acc.id)


def test_update_recurring_payment_requires_amount_when_changing_account(user):
    old_acc, new_acc = account(), account()
    item = payment(old_acc.id)
    session = FakeSession(execute_values=[[(item, old_acc)]])
    setup_overrides(user, session)
    try:
        response = client.patch(f"/api/v1/recurring-payments/{item.id}", json={
            "account_id": str(new_acc.id),
        })
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422


def test_update_recurring_payment_rejects_unknown_timezone(user):
    acc = account()
    item = payment(acc.id)
    session = FakeSession(execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.patch(f"/api/v1/recurring-payments/{item.id}", json={
            "timezone": "Mars/Olympus",
        })
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422


def test_update_recurring_payment_returns_not_found(user):
    session = FakeSession()
    setup_overrides(user, session)
    try:
        response = client.patch(f"/api/v1/recurring-payments/{uuid4()}", json={"name": "Rent"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 404


@pytest.mark.parametrize("payload", [{}, {"amount": None}, {"frequency": None}, {"interval": 0}])
def test_update_recurring_payment_rejects_invalid_payload(user, payload):
    acc = account()
    item = payment(acc.id)
    session = FakeSession(execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.patch(f"/api/v1/recurring-payments/{item.id}", json=payload)
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422


def test_delete_recurring_payment(user):
    acc = account()
    item = payment(acc.id)
    session = FakeSession(execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.delete(f"/api/v1/recurring-payments/{item.id}")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 204
    assert session.deleted is item
    assert session.committed is True


def test_delete_recurring_payment_returns_not_found(user):
    session = FakeSession()
    setup_overrides(user, session)
    try:
        response = client.delete(f"/api/v1/recurring-payments/{uuid4()}")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 404


def test_forecast_lists_all_upcoming_occurrences_and_currency_totals(user):
    acc = account()
    item = payment(acc.id, due=date.today(), frequency="weekly", interval=1)
    session = FakeSession(execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.get("/api/v1/recurring-payments/forecast?days=14")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert len(response.json()["items"]) == 3
    assert response.json()["totals"] == [{"currency": "RUB", "amount": "75000.00"}]


def test_forecast_includes_one_overdue_occurrence(user):
    acc = account()
    item = payment(acc.id, due=date.today() - timedelta(days=1))
    session = FakeSession(execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.get("/api/v1/recurring-payments/forecast")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["items"][0]["overdue"] is True


def test_forecast_includes_only_one_overdue_occurrence_for_old_schedule(user):
    acc = account()
    old_due = date.today() - timedelta(days=90)
    item = payment(acc.id, due=old_due, frequency="monthly", interval=1)
    session = FakeSession(execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.get("/api/v1/recurring-payments/forecast?days=30")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    items = response.json()["items"]
    overdue_items = [entry for entry in items if entry["overdue"]]
    assert len(overdue_items) == 1
    assert overdue_items[0]["due_date"] == old_due.isoformat()
    assert all(date.fromisoformat(entry["due_date"]) >= date.today() for entry in items[1:])


def test_forecast_rejects_invalid_horizon(user):
    session = FakeSession()
    setup_overrides(user, session)
    try:
        response = client.get("/api/v1/recurring-payments/forecast?days=0")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422


def test_mark_recurring_payment_paid_creates_transaction_and_advances_due_date(user):
    acc = account()
    item = payment(acc.id, due=date(2026, 12, 20))
    session = FakeSession(scalar_values=[None], execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.post(f"/api/v1/recurring-payments/{item.id}/pay")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 201
    assert session.added.kind == "expense"
    assert session.added.recurring_payment_id == item.id
    assert item.next_due_date == date(2027, 1, 20)
    assert session.committed is True


def test_mark_recurring_payment_paid_rejects_paused_item(user):
    acc = account()
    item = payment(acc.id, active=False)
    session = FakeSession(execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.post(f"/api/v1/recurring-payments/{item.id}/pay")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 409


def test_mark_recurring_payment_paid_rejects_duplicate_occurrence(user):
    acc = account()
    item = payment(acc.id)
    session = FakeSession(scalar_values=[uuid4()], execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.post(f"/api/v1/recurring-payments/{item.id}/pay")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 409


def test_mark_recurring_payment_paid_rejects_unknown_timezone(user):
    acc = account()
    item = payment(acc.id)
    item.timezone = "Mars/Olympus"
    session = FakeSession(scalar_values=[None], execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.post(f"/api/v1/recurring-payments/{item.id}/pay")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422


def test_mark_recurring_payment_paid_handles_unique_constraint_race(user):
    acc = account()
    item = payment(acc.id)
    session = FakeSession(
        scalar_values=[None], execute_values=[[(item, acc)]],
        commit_error=IntegrityError("statement", {}, RuntimeError("duplicate")),
    )
    setup_overrides(user, session)
    try:
        response = client.post(f"/api/v1/recurring-payments/{item.id}/pay")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 409
    assert session.rolled_back is True


def test_recurring_create_rejects_invalid_amount_frequency_and_interval(user):
    acc = account()
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    try:
        response = client.post("/api/v1/recurring-payments", json={
            "account_id": str(acc.id), "name": "Rent", "amount": "0",
            "frequency": "daily", "interval": 0, "next_due_date": "2026-12-20",
        })
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422


def test_create_recurring_income_rule(user):
    acc = account()
    session = FakeSession(scalar_values=[acc])
    setup_overrides(user, session)
    try:
        response = client.post("/api/v1/recurring-payments", json={
            "account_id": str(acc.id), "name": "Зарплата", "amount": "50000",
            "kind": "income", "frequency": "monthly", "interval": 1,
            "next_due_date": "2026-12-25", "timezone": "Europe/Moscow",
        })
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 201
    assert response.json()["kind"] == "income"
    assert session.added.kind == "income"


def test_mark_recurring_income_paid_records_income_transaction(user):
    acc = account()
    item = payment(acc.id, due=date(2026, 12, 20), kind="income")
    session = FakeSession(scalar_values=[None], execute_values=[[(item, acc)]])
    setup_overrides(user, session)
    try:
        response = client.post(f"/api/v1/recurring-payments/{item.id}/pay")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 201
    assert session.added.kind == "income"
