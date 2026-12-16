from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.main import app

client = TestClient(app)


class Rows:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def all(self):
        return self.rows

    def scalars(self):
        return self


class Session:
    def __init__(self, *, scalar=(), scalars=(), execute=(), stored=None, commit_error=None):
        self.scalar_values = list(scalar)
        self.scalar_rows = list(scalars)
        self.execute_rows = list(execute)
        self.stored = stored or {}
        self.commit_error = commit_error
        self.rolled_back = False
        self.added = []
        self.deleted = None
        self.committed = False

    async def scalar(self, statement):
        return self.scalar_values.pop(0) if self.scalar_values else None

    async def scalars(self, statement):
        return Rows(self.scalar_rows.pop(0) if self.scalar_rows else [])

    async def execute(self, statement):
        return Rows(self.execute_rows.pop(0) if self.execute_rows else [])

    async def get(self, model, key):
        return self.stored.get((model, key))

    def add(self, instance):
        if getattr(instance, "id", None) is None:
            instance.id = uuid4()
        if hasattr(instance, "is_active") and instance.is_active is None:
            instance.is_active = True
        self.added.append(instance)

    async def flush(self):
        return None

    async def commit(self):
        if self.commit_error:
            raise self.commit_error
        self.committed = True

    async def rollback(self):
        self.rolled_back = True

    async def refresh(self, instance):
        return None

    async def delete(self, instance):
        self.deleted = instance


@pytest.fixture
def user():
    return SimpleNamespace(id=uuid4(), telegram_id=67890)


def setup(user, session):
    async def user_dependency():
        return user

    async def session_dependency():
        yield session

    app.dependency_overrides[get_current_telegram_user] = user_dependency
    app.dependency_overrides[get_db_session] = session_dependency


def clear():
    app.dependency_overrides.clear()


def goal(user, **kwargs):
    values = dict(
        id=uuid4(), user_id=user.id, name="Резерв", target_amount=Decimal("1000"),
        currency="EUR", due_date=date(2027, 12, 31), is_completed=False,
        created_at=date(2026, 12, 1),
    )
    values.update(kwargs)
    return SimpleNamespace(**values)


def account(user, **kwargs):
    values = dict(
        id=uuid4(),
        user_id=user.id,
        name="Основной",
        currency="EUR",
        opening_balance=Decimal("100"),
    )
    values.update(kwargs)
    return SimpleNamespace(**values)


def budget(user, **kwargs):
    values = dict(
        id=uuid4(), user_id=user.id, account_id=None, category="Продукты",
        amount=Decimal("500"), currency="EUR", period="monthly",
        starts_on=date(2026, 12, 1), is_active=True,
    )
    values.update(kwargs)
    return SimpleNamespace(**values)


def test_local_day_start_utc_respects_timezone_and_daylight_saving():
    from app.api.routes.planning import local_day_start_utc

    winter = local_day_start_utc(date(2026, 1, 15), "Europe/Amsterdam")
    summer = local_day_start_utc(date(2026, 7, 15), "Europe/Amsterdam")

    assert winter.isoformat() == "2026-01-14T23:00:00+00:00"
    assert summer.isoformat() == "2026-07-14T22:00:00+00:00"


def test_monthly_goal_contribution_uses_calendar_month_boundaries():
    from app.api.routes.planning import monthly_required_contribution

    target = Decimal("1000")
    current = Decimal("250")
    assert monthly_required_contribution(
        target, current, date(2027, 1, 15), date(2026, 12, 15)
    ) == Decimal("750.00")
    assert monthly_required_contribution(
        target, current, date(2027, 2, 16), date(2026, 12, 15)
    ) == Decimal("250.00")
    assert monthly_required_contribution(
        target, current, date(2026, 12, 15), date(2026, 12, 15)
    ) is None
    assert monthly_required_contribution(
        target, target, date(2027, 12, 15), date(2026, 12, 15)
    ) is None


def test_period_end_handles_weekly_monthly_and_leap_year():
    from app.api.routes.planning import period_end

    assert period_end(date(2026, 12, 1), "weekly") == date(2026, 12, 7)
    assert period_end(date(2026, 1, 31), "monthly") == date(2026, 2, 27)
    assert period_end(date(2024, 2, 29), "yearly") == date(2025, 2, 27)


def test_list_budgets_returns_spend_and_remaining(user):
    item = budget(user)
    session = Session(scalars=[[item]], scalar=[Decimal("125")])
    setup(user, session)
    try:
        response = client.get("/api/v1/planning/budgets")
    finally:
        clear()
    assert response.status_code == 200
    assert Decimal(response.json()[0]["spent"]) == Decimal("125")
    assert Decimal(response.json()[0]["remaining"]) == Decimal("375")
    assert Decimal(response.json()[0]["usage_percent"]) == Decimal("25")


def test_create_budget_validates_owned_account_and_currency(user):
    acc = account(user)
    session = Session(scalar=[acc, Decimal("0")])
    setup(user, session)
    try:
        response = client.post("/api/v1/planning/budgets", json={
            "account_id": str(acc.id), "category": "Продукты", "amount": "500",
            "currency": "EUR", "period": "monthly", "starts_on": "2026-12-01",
        })
    finally:
        clear()
    assert response.status_code == 201
    assert session.added[0].user_id == user.id
    assert session.committed


def test_create_budget_rejects_amount_beyond_currency_precision(user):
    setup(user, Session())
    try:
        response = client.post("/api/v1/planning/budgets", json={
            "category": "Travel", "amount": "100.50", "currency": "JPY",
            "period": "monthly", "starts_on": "2026-12-01",
        })
    finally:
        clear()
    assert response.status_code == 422


def test_update_budget_rejects_amount_beyond_currency_precision(user):
    item = budget(user, currency="JPY", amount=Decimal("100"))
    session = Session(scalar=[item])
    setup(user, session)
    try:
        response = client.patch(
            f"/api/v1/planning/budgets/{item.id}", json={"amount": "100.50"}
        )
    finally:
        clear()
    assert response.status_code == 422
    assert session.committed is False


def test_create_budget_rejects_foreign_account(user):
    setup(user, Session())
    try:
        response = client.post("/api/v1/planning/budgets", json={
            "account_id": str(uuid4()), "category": "Продукты", "amount": "500",
            "currency": "EUR", "starts_on": "2026-12-01",
        })
    finally:
        clear()
    assert response.status_code == 404


def test_create_budget_rejects_account_currency_mismatch(user):
    acc = account(user, currency="USD")
    setup(user, Session(scalar=[acc]))
    try:
        response = client.post("/api/v1/planning/budgets", json={
            "account_id": str(acc.id), "category": "Продукты", "amount": "500",
            "currency": "EUR", "starts_on": "2026-12-01",
        })
    finally:
        clear()
    assert response.status_code == 422


def test_update_budget_changes_limit(user):
    item = budget(user)
    session = Session(scalar=[item, Decimal("200")])
    setup(user, session)
    try:
        response = client.patch(f"/api/v1/planning/budgets/{item.id}", json={"amount": "700"})
    finally:
        clear()
    assert response.status_code == 200
    assert Decimal(response.json()["amount"]) == Decimal("700")


def test_update_budget_not_found(user):
    setup(user, Session())
    try:
        response = client.patch(f"/api/v1/planning/budgets/{uuid4()}", json={"amount": "700"})
    finally:
        clear()
    assert response.status_code == 404


def test_delete_budget(user):
    item = budget(user)
    session = Session(scalar=[item])
    setup(user, session)
    try:
        response = client.delete(f"/api/v1/planning/budgets/{item.id}")
    finally:
        clear()
    assert response.status_code == 204
    assert session.deleted is item


def test_goal_creation_and_progress(user):
    session = Session(scalar=[Decimal("0")])
    setup(user, session)
    try:
        response = client.post("/api/v1/planning/goals", json={
            "name": "Резерв", "target_amount": "1000", "currency": "EUR",
            "due_date": "2027-12-31",
        })
    finally:
        clear()
    assert response.status_code == 201
    assert response.json()["current_amount"] == "0"
    assert session.added[0].user_id == user.id


def test_goal_creation_rejects_amount_beyond_currency_precision(user):
    setup(user, Session())
    try:
        response = client.post("/api/v1/planning/goals", json={
            "name": "JPY reserve", "target_amount": "100.50", "currency": "JPY",
        })
    finally:
        clear()
    assert response.status_code == 422


def test_goal_contribution_rejects_amount_beyond_currency_precision(user):
    item = goal(user, currency="JPY", target_amount=Decimal("1000"))
    session = Session(scalar=[item, Decimal("0")])
    setup(user, session)
    try:
        response = client.post(f"/api/v1/planning/goals/{item.id}/contributions", json={
            "amount": "10.50", "contributed_on": "2026-12-15",
        })
    finally:
        clear()
    assert response.status_code == 422
    assert session.committed is False


def test_list_goals_and_contribution_history(user):
    item = goal(user)
    contribution = SimpleNamespace(
        id=uuid4(), amount=Decimal("100"), contributed_on=date(2026, 12, 10), note="Первый взнос"
    )
    session = Session(scalars=[[item], [contribution]], scalar=[Decimal("100"), item])
    setup(user, session)
    try:
        listed = client.get("/api/v1/planning/goals")
        history = client.get(f"/api/v1/planning/goals/{item.id}/contributions")
    finally:
        clear()
    assert listed.status_code == 200
    assert Decimal(listed.json()[0]["current_amount"]) == Decimal("100")
    assert history.status_code == 200
    assert history.json()[0]["note"] == "Первый взнос"


def test_goal_contribution_updates_completion(user):
    item = goal(user)
    session = Session(scalar=[item, Decimal("900"), Decimal("1000")])
    setup(user, session)
    try:
        response = client.post(f"/api/v1/planning/goals/{item.id}/contributions", json={
            "amount": "100", "contributed_on": "2026-12-15", "note": "Финальный взнос",
        })
    finally:
        clear()
    assert response.status_code == 201
    assert item.is_completed is True
    assert response.json()["is_completed"] is True


def test_goal_contribution_cannot_exceed_target(user):
    item = goal(user)
    setup(user, Session(scalar=[item, Decimal("950")]))
    try:
        response = client.post(f"/api/v1/planning/goals/{item.id}/contributions", json={
            "amount": "100", "contributed_on": "2026-12-15",
        })
    finally:
        clear()
    assert response.status_code == 422


def test_goal_and_history_are_owner_scoped(user):
    setup(user, Session())
    try:
        response = client.get(f"/api/v1/planning/goals/{uuid4()}/contributions")
    finally:
        clear()
    assert response.status_code == 404


def test_delete_goal(user):
    item = goal(user)
    session = Session(scalar=[item])
    setup(user, session)
    try:
        response = client.delete(f"/api/v1/planning/goals/{item.id}")
    finally:
        clear()
    assert response.status_code == 204
    assert session.deleted is item


def test_net_worth_keeps_currencies_separate(user):
    acc = account(user)
    session = Session(scalar=[Decimal("50")], execute=[[acc], []])
    setup(user, session)
    try:
        response = client.get("/api/v1/planning/net-worth")
    finally:
        clear()
    assert response.status_code == 200
    assert Decimal(str(response.json()["by_currency"][0]["net_worth"])) == Decimal("150")


def test_liability_create_and_list(user):
    liability = SimpleNamespace(
        id=uuid4(), user_id=user.id, name="Кредит", amount=Decimal("250"),
        currency="EUR", due_date=date(2027, 1, 1), is_active=True,
    )
    session = Session(scalars=[[liability]])
    setup(user, session)
    try:
        created = client.post("/api/v1/planning/liabilities", json={
            "name": "Кредит", "amount": "250", "currency": "EUR", "due_date": "2027-01-01",
        })
    finally:
        clear()
    assert created.status_code == 201
    assert session.added[0].user_id == user.id


def test_liability_create_rejects_amount_beyond_currency_precision(user):
    setup(user, Session())
    try:
        response = client.post("/api/v1/planning/liabilities", json={
            "name": "JPY debt", "amount": "100.50", "currency": "JPY",
        })
    finally:
        clear()
    assert response.status_code == 422


def test_liability_update_rejects_amount_beyond_currency_precision(user):
    liability = SimpleNamespace(
        id=uuid4(), user_id=user.id, name="JPY debt", amount=Decimal("100"),
        currency="JPY", due_date=None, is_active=True,
    )
    session = Session(scalar=[liability])
    setup(user, session)
    try:
        response = client.patch(
            f"/api/v1/planning/liabilities/{liability.id}", json={"amount": "100.50"}
        )
    finally:
        clear()
    assert response.status_code == 422
    assert session.committed is False


def test_cash_flow_projects_recurring_income_expenses_and_balance(user):
    acc = account(user)
    expense = SimpleNamespace(
        id=uuid4(), account_id=acc.id, amount=Decimal("100"), name="Аренда",
        kind="expense", next_due_date=date.today(), frequency="monthly", interval=1,
        anchor_day=date.today().day, anchor_month=date.today().month,
    )
    income = SimpleNamespace(
        id=uuid4(), account_id=acc.id, amount=Decimal("50"), name="Зарплата",
        kind="income", next_due_date=date.today(), frequency="monthly", interval=1,
        anchor_day=date.today().day, anchor_month=date.today().month,
    )
    session = Session(scalars=[[expense, income], [acc]])
    setup(user, session)
    try:
        response = client.get("/api/v1/planning/cash-flow?days=30")
    finally:
        clear()
    assert response.status_code == 200
    events = response.json()["events"]
    assert [event["kind"] for event in events] == ["income", "expense"]
    assert Decimal(events[0]["projected_balance_after"]) == Decimal("150")
    assert Decimal(response.json()["balances"][0]["projected_balance"]) == Decimal("50")
    assert Decimal(
        response.json()["month_end_balances"][0]["projected_balance"]
    ) == Decimal("50")


def test_anomalies_returns_statistical_signals(user):
    session = Session(execute=[[("Продукты", "EUR", Decimal("1500"), Decimal("4000"), 2, 4)]])
    setup(user, session)
    try:
        response = client.get("/api/v1/planning/anomalies")
    finally:
        clear()
    assert response.status_code == 200
    assert response.json()["alerts"][0]["category"] == "Продукты"


def test_notification_preferences_validate_timezone_and_persist(user):
    from app.models import NotificationPreference

    session = Session(stored={(NotificationPreference, user.id): None})
    setup(user, session)
    try:
        response = client.put("/api/v1/planning/notifications/preferences", json={
            "enabled": True, "payment_reminders": True, "budget_warnings": False,
            "anomaly_alerts": True, "days_before_payment": 3, "timezone": "Europe/Amsterdam",
        })
    finally:
        clear()
    assert response.status_code == 200
    assert session.added[0].timezone == "Europe/Amsterdam"


def test_notification_preferences_reject_unknown_timezone(user):
    setup(user, Session())
    try:
        response = client.put("/api/v1/planning/notifications/preferences", json={
            "enabled": True, "payment_reminders": True, "budget_warnings": True,
            "anomaly_alerts": True, "days_before_payment": 1, "timezone": "Mars/Olympus",
        })
    finally:
        clear()
    assert response.status_code == 422


def test_list_liabilities_returns_user_rows(user):
    liability = SimpleNamespace(
        id=uuid4(), name="Кредит", amount=Decimal("250"), currency="EUR",
        due_date=date(2027, 1, 1), is_active=True,
    )
    setup(user, Session(scalars=[[liability]]))
    try:
        response = client.get("/api/v1/planning/liabilities")
    finally:
        clear()
    assert response.status_code == 200
    assert response.json()[0]["name"] == "Кредит"


def test_update_liability_changes_amount_and_status(user):
    liability = SimpleNamespace(
        id=uuid4(), user_id=user.id, name="Кредит", amount=Decimal("250"),
        currency="EUR", due_date=None, is_active=True,
    )
    session = Session(scalar=[liability])
    setup(user, session)
    try:
        response = client.patch(
            f"/api/v1/planning/liabilities/{liability.id}",
            json={"amount": "200", "is_active": False},
        )
    finally:
        clear()
    assert response.status_code == 200
    assert Decimal(response.json()["amount"]) == Decimal("200")
    assert response.json()["is_active"] is False


def test_update_liability_rejects_foreign_or_missing_row(user):
    setup(user, Session())
    try:
        response = client.patch(
            f"/api/v1/planning/liabilities/{uuid4()}",
            json={"name": "Other"},
        )
    finally:
        clear()
    assert response.status_code == 404


def test_delete_liability(user):
    liability = SimpleNamespace(id=uuid4(), user_id=user.id)
    session = Session(scalar=[liability])
    setup(user, session)
    try:
        response = client.delete(f"/api/v1/planning/liabilities/{liability.id}")
    finally:
        clear()
    assert response.status_code == 204
    assert session.deleted is liability


def test_get_notification_preferences_creates_defaults(user):
    session = Session()
    setup(user, session)
    try:
        response = client.get("/api/v1/planning/notifications/preferences")
    finally:
        clear()
    assert response.status_code == 200
    assert session.added[0].user_id == user.id
    assert session.committed


def test_anomalies_do_not_flag_small_or_normal_changes(user):
    session = Session(execute=[[("Продукты", "EUR", Decimal("200"), Decimal("1000"), 2, 4)]])
    setup(user, session)
    try:
        response = client.get("/api/v1/planning/anomalies")
    finally:
        clear()
    assert response.status_code == 200
    assert response.json()["alerts"] == []


def test_first_due_on_or_after_skips_old_weekly_and_monthly_occurrences():
    from app.api.routes.planning import first_due_on_or_after

    assert first_due_on_or_after(
        date(2020, 1, 1), date(2026, 12, 15), "weekly", 1
    ) == date(2026, 12, 16)

    assert first_due_on_or_after(
        date(2020, 1, 31), date(2026, 12, 15), "monthly", 1
    ) >= date(2026, 12, 15)


def test_cash_flow_skips_old_monthly_occurrences_without_losing_anchor_day():
    from app.api.routes.planning import first_due_on_or_after

    assert first_due_on_or_after(
        date(2026, 1, 31),
        date(2026, 3, 1),
        "monthly",
        1,
        anchor_day=31,
        anchor_month=1,
    ) == date(2026, 3, 31)


def test_period_bounds_roll_forward_from_original_anchor():
    from app.api.routes.planning import period_bounds

    anchor = date(2026, 1, 31)
    assert period_bounds(anchor, "monthly", date(2026, 2, 28)) == (
        date(2026, 2, 28), date(2026, 3, 30)
    )
    assert period_bounds(anchor, "monthly", date(2026, 3, 31)) == (
        date(2026, 3, 31), date(2026, 4, 29)
    )
    assert period_bounds(date(2024, 2, 29), "yearly", date(2025, 2, 28)) == (
        date(2025, 2, 28), date(2026, 2, 27)
    )


def test_create_budget_returns_conflict_for_duplicate_global_scope(user):
    from sqlalchemy.exc import IntegrityError

    session = Session(
        commit_error=IntegrityError("insert", {}, RuntimeError("duplicate"))
    )
    setup(user, session)
    try:
        response = client.post("/api/v1/planning/budgets", json={
            "category": "Продукты", "amount": "500", "currency": "EUR",
            "period": "monthly", "starts_on": "2026-12-01",
        })
    finally:
        clear()
    assert response.status_code == 409
    assert session.rolled_back is True


def test_update_budget_returns_conflict_for_duplicate_scope(user):
    from sqlalchemy.exc import IntegrityError

    item = budget(user)
    session = Session(
        scalar=[item],
        commit_error=IntegrityError("update", {}, RuntimeError("duplicate")),
    )
    setup(user, session)
    try:
        response = client.patch(
            f"/api/v1/planning/budgets/{item.id}",
            json={"category": "Жильё"},
        )
    finally:
        clear()
    assert response.status_code == 409
    assert session.rolled_back is True
