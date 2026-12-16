from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from aiogram.exceptions import TelegramAPIError
from sqlalchemy.exc import IntegrityError

from app.bot import notifications


class Result:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows

    def scalars(self):
        return self


class FakeSession:
    def __init__(self, result_rows, *, delivered=None, commit_error=None):
        self.result_rows = list(result_rows)
        self.delivered = delivered
        self.lock_acquired = True
        self.scalar_values = []
        self.commit_error = commit_error
        self.added = []
        self.committed = False
        self.rolled_back = False

    async def execute(self, statement):
        return Result(self.result_rows.pop(0) if self.result_rows else [])

    async def scalar(self, statement):
        sql = str(statement)
        if "pg_try_advisory_xact_lock" in sql:
            return self.lock_acquired
        if "notification_deliveries" in sql:
            return self.delivered
        if self.scalar_values:
            return self.scalar_values.pop(0)
        return self.delivered

    def add(self, instance):
        self.added.append(instance)

    async def commit(self):
        if self.commit_error:
            raise self.commit_error
        self.committed = True

    async def rollback(self):
        self.rolled_back = True


class SessionContext:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *args):
        return None


class FakeBot:
    def __init__(self, error=None):
        self.messages = []
        self.error = error

    async def send_message(self, chat_id, text):
        if self.error:
            raise self.error
        self.messages.append((chat_id, text))


def fixture_rows(days_before=0, timezone="UTC"):
    user = SimpleNamespace(id=uuid4(), telegram_id=123456)
    preferences = SimpleNamespace(
        timezone=timezone,
        days_before_payment=days_before,
        payment_reminders=True,
        budget_warnings=False,
        anomaly_alerts=False,
    )
    due = datetime.now(ZoneInfo(timezone)).date() + timedelta(days=days_before)
    payment = SimpleNamespace(
        id=uuid4(), next_due_date=due, name="Аренда", amount=Decimal("25000"), kind="expense",
    )
    account = SimpleNamespace(
        id=uuid4(), currency="EUR", opening_balance=Decimal("100000")
    )
    return user, preferences, payment, account


@pytest.mark.asyncio
async def test_dispatch_sends_and_records_due_payment_reminder(monkeypatch):
    user, preferences, payment, account = fixture_rows()
    session = FakeSession([[(user, preferences)], [(payment, account)]])
    monkeypatch.setattr(notifications, "AsyncSessionFactory", lambda: SessionContext(session))
    bot = FakeBot()

    sent = await notifications.dispatch_due_payment_reminders(bot)

    assert sent == 1
    assert bot.messages[0][0] == user.telegram_id
    assert "Аренда" in bot.messages[0][1]
    assert "Баланс сейчас: 100000.00 EUR" in bot.messages[0][1]
    assert "После события: 75000.00 EUR" in bot.messages[0][1]
    assert session.added[0].event_key == (
        f"payment-reminder:{payment.id}:{payment.next_due_date.isoformat()}"
    )
    assert session.committed is True


@pytest.mark.asyncio
async def test_dispatch_sends_overdue_payment_reminder_after_worker_downtime(monkeypatch):
    user, preferences, payment, account = fixture_rows(days_before=1)
    payment.next_due_date = datetime.now(ZoneInfo(preferences.timezone)).date() - timedelta(days=3)
    session = FakeSession([[(user, preferences)], [(payment, account)]])
    monkeypatch.setattr(notifications, "AsyncSessionFactory", lambda: SessionContext(session))
    bot = FakeBot()

    sent = await notifications.dispatch_due_payment_reminders(bot)

    assert sent == 1
    assert "просрочен на 3 дн." in bot.messages[0][1]
    assert "через 1 дн." not in bot.messages[0][1]
    assert session.added[0].event_key.endswith(payment.next_due_date.isoformat())


@pytest.mark.asyncio
async def test_dispatch_skips_event_locked_by_another_worker(monkeypatch):
    user, preferences, payment, account = fixture_rows()
    session = FakeSession([[(user, preferences)], [(payment, account)]])
    session.lock_acquired = False
    monkeypatch.setattr(notifications, "AsyncSessionFactory", lambda: SessionContext(session))
    bot = FakeBot()

    sent = await notifications.dispatch_due_payment_reminders(bot)

    assert sent == 0
    assert bot.messages == []
    assert session.added == []
    assert session.committed is False


@pytest.mark.asyncio
async def test_dispatch_skips_already_delivered_reminder(monkeypatch):
    user, preferences, payment, account = fixture_rows()
    session = FakeSession([[(user, preferences)], [(payment, account)]], delivered=uuid4())
    monkeypatch.setattr(notifications, "AsyncSessionFactory", lambda: SessionContext(session))
    bot = FakeBot()

    sent = await notifications.dispatch_due_payment_reminders(bot)

    assert sent == 0
    assert bot.messages == []
    assert session.added == []


@pytest.mark.asyncio
async def test_dispatch_skips_invalid_user_timezone(monkeypatch):
    user, preferences, _, _ = fixture_rows()
    preferences.timezone = "Mars/Olympus"
    session = FakeSession([[(user, preferences)]])
    monkeypatch.setattr(notifications, "AsyncSessionFactory", lambda: SessionContext(session))
    bot = FakeBot()

    sent = await notifications.dispatch_due_payment_reminders(bot)

    assert sent == 0
    assert bot.messages == []


@pytest.mark.asyncio
async def test_dispatch_retries_when_telegram_rejects_delivery(monkeypatch):
    user, preferences, payment, account = fixture_rows()
    session = FakeSession([[(user, preferences)], [(payment, account)]])
    monkeypatch.setattr(notifications, "AsyncSessionFactory", lambda: SessionContext(session))
    bot = FakeBot(TelegramAPIError(method=SimpleNamespace(), message="blocked"))

    sent = await notifications.dispatch_due_payment_reminders(bot)

    assert sent == 0
    assert session.added == []
    assert session.committed is False


@pytest.mark.asyncio
async def test_dispatch_rolls_back_duplicate_delivery_claim(monkeypatch):
    user, preferences, payment, account = fixture_rows()
    session = FakeSession(
        [[(user, preferences)], [(payment, account)]],
        commit_error=IntegrityError("insert", {}, RuntimeError("duplicate")),
    )
    monkeypatch.setattr(notifications, "AsyncSessionFactory", lambda: SessionContext(session))
    bot = FakeBot()

    sent = await notifications.dispatch_due_payment_reminders(bot)

    assert sent == 0
    assert session.rolled_back is True


@pytest.mark.asyncio
async def test_notification_loop_propagates_cancellation(monkeypatch):
    async def cancel_sleep(_seconds):
        raise notifications.asyncio.CancelledError

    monkeypatch.setattr(notifications.asyncio, "sleep", cancel_sleep)
    monkeypatch.setattr(notifications, "dispatch_due_payment_reminders", _return_zero)

    with pytest.raises(notifications.asyncio.CancelledError):
        await notifications.notification_loop(FakeBot())


async def _return_zero(_bot):
    return 0


@pytest.mark.asyncio
async def test_dispatch_sends_budget_warning_when_payment_reminders_are_disabled(monkeypatch):
    from datetime import date

    user, preferences, _, _ = fixture_rows()
    preferences.payment_reminders = False
    preferences.budget_warnings = True
    budget = SimpleNamespace(
        id=uuid4(), user_id=user.id, account_id=None, category="Продукты",
        amount=Decimal("500"), currency="EUR", period="monthly",
        starts_on=date.today().replace(day=1), is_active=True,
    )
    session = FakeSession([[(user, preferences)], [budget]])
    session.scalar_values = [Decimal("450"), None]
    monkeypatch.setattr(notifications, "AsyncSessionFactory", lambda: SessionContext(session))
    bot = FakeBot()

    sent = await notifications.dispatch_due_payment_reminders(bot)

    assert sent == 1
    assert "Бюджет почти исчерпан" in bot.messages[0][1]
    assert session.added[0].event_key.startswith("budget-warning:")


@pytest.mark.asyncio
async def test_dispatch_sends_anomaly_alert_when_enabled(monkeypatch):
    user, preferences, _, _ = fixture_rows()
    preferences.payment_reminders = False
    preferences.budget_warnings = False
    preferences.anomaly_alerts = True
    anomaly = ("Продукты", "EUR", Decimal("1500"), Decimal("4000"), 2, 4)
    session = FakeSession([[(user, preferences)], [anomaly]])
    monkeypatch.setattr(notifications, "AsyncSessionFactory", lambda: SessionContext(session))
    bot = FakeBot()

    sent = await notifications.dispatch_due_payment_reminders(bot)

    assert sent == 1
    assert "Необычный рост расходов" in bot.messages[0][1]
    assert session.added[0].event_key.startswith("spending-anomaly:")
