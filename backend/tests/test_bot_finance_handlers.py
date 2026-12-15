from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot import handlers


class FakeSession:
    def __init__(self) -> None:
        self.committed = False
        self.added = None

    def add(self, instance: object) -> None:
        self.added = instance

    async def flush(self) -> None:
        return None

    async def __aenter__(self) -> "FakeSession":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        return None


def message(text: str | None, sender_id: int | None = 123) -> SimpleNamespace:
    sender = SimpleNamespace(id=sender_id) if sender_id is not None else None
    return SimpleNamespace(text=text, from_user=sender, answer=AsyncMock())


def patch_session(monkeypatch: pytest.MonkeyPatch) -> FakeSession:
    session = FakeSession()
    monkeypatch.setattr(handlers, "AsyncSessionFactory", lambda: session)
    return session


@pytest.mark.asyncio
async def test_account_handler_requires_arguments() -> None:
    msg = message("/account")

    await handlers.account_handler(msg)

    assert "Формат" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_account_handler_rejects_invalid_currency() -> None:
    msg = message("/account EU Main")

    await handlers.account_handler(msg)

    assert "ISO 4217" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_account_handler_creates_account(monkeypatch: pytest.MonkeyPatch) -> None:
    session = patch_session(monkeypatch)
    account = SimpleNamespace(name="Main account", currency="EUR")
    create_account = AsyncMock(return_value=account)
    monkeypatch.setattr(handlers, "create_user_account", create_account)
    monkeypatch.setattr(handlers, "get_user_display_currency", AsyncMock(return_value="EUR"))
    msg = message("/account eur Main account")

    await handlers.account_handler(msg)

    create_account.assert_awaited_once_with(session, 123, "Main account", "EUR")
    assert "создан" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_account_handler_reports_account_creation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    patch_session(monkeypatch)
    monkeypatch.setattr(
        handlers,
        "create_user_account",
        AsyncMock(side_effect=ValueError("Already exists")),
    )
    msg = message("/account EUR Main")

    await handlers.account_handler(msg)

    assert "Already exists" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_account_handler_rejects_unknown_iso_currency() -> None:
    msg = message("/account ZZZ Main")

    await handlers.account_handler(msg)

    assert "ISO 4217" in msg.answer.await_args.args[0]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1250", Decimal("1250")),
        ("12,50", Decimal("12.50")),
        ("0.0001", Decimal("0.0001")),
    ],
)
def test_parse_amount_accepts_valid_values(raw: str, expected: Decimal) -> None:
    assert handlers._parse_amount(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["abc", "0", "-2", "NaN", "Infinity", "1.00001", "1000000000000000"],
 )
def test_parse_amount_rejects_invalid_values(raw: str) -> None:
    with pytest.raises(ValueError):
        handlers._parse_amount(raw)


@pytest.mark.asyncio
async def test_transaction_handler_requires_amount() -> None:
    msg = message("/income")

    await handlers._transaction_handler(msg, "income")

    assert "Формат" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_transaction_handler_rejects_invalid_amount() -> None:
    msg = message("/expense abc")

    await handlers._transaction_handler(msg, "expense")

    assert "распознать" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_transaction_handler_requires_account(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_session(monkeypatch)
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=None))
    msg = message("/income 100 Salary")

    await handlers._transaction_handler(msg, "income")

    assert "создай счёт" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_transaction_handler_saves_expense(monkeypatch: pytest.MonkeyPatch) -> None:
    session = patch_session(monkeypatch)
    account = SimpleNamespace(currency="EUR")
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=account))
    save_transaction = AsyncMock()
    monkeypatch.setattr(handlers, "add_transaction", save_transaction)
    monkeypatch.setattr(handlers, "get_user_display_currency", AsyncMock(return_value="EUR"))
    monkeypatch.setattr(
        handlers, "convert_amount_for_display", AsyncMock(return_value=Decimal("25.50"))
    )
    msg = message("/expense 25.50 Food Lunch")

    await handlers._transaction_handler(msg, "expense")

    save_transaction.assert_awaited_once_with(
        session,
        account,
        "expense",
        Decimal("25.50"),
        "Food",
        "Lunch",
    )
    assert "Расход сохранён" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_transaction_handler_rejects_amount_beyond_account_currency_precision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = patch_session(monkeypatch)
    account = SimpleNamespace(id="jpy-account", currency="JPY")
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=account))
    msg = message("/expense 25.50 Food")

    await handlers._transaction_handler(msg, "expense")

    assert "JPY supports at most 0 decimal places" in msg.answer.await_args.args[0]
    assert session.committed is False
    assert session.added is None


async def test_transaction_handler_ignores_message_without_sender() -> None:
    msg = message("/income 10", sender_id=None)

    await handlers._transaction_handler(msg, "income")

    msg.answer.assert_not_awaited()


@pytest.mark.asyncio
async def test_balance_handler_requires_account(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_session(monkeypatch)
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=None))
    msg = message("/balance")

    await handlers.balance_handler(msg)

    assert "Счёт ещё не создан" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_balance_handler_shows_calculated_balance(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_session(monkeypatch)
    account = SimpleNamespace(name="Main", currency="EUR")
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=account))
    monkeypatch.setattr(
        handlers,
        "calculate_balance",
        AsyncMock(return_value=Decimal("125.5000")),
    )
    monkeypatch.setattr(handlers, "get_user_display_currency", AsyncMock(return_value="EUR"))
    monkeypatch.setattr(
        handlers, "convert_amount_for_display", AsyncMock(return_value=Decimal("125.5000"))
    )
    msg = message("/balance")

    await handlers.balance_handler(msg)

    assert "125.50 EUR" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_history_handler_requires_account(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_session(monkeypatch)
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=None))
    msg = message("/history")

    await handlers.history_handler(msg)

    assert "создай счёт" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_history_handler_reports_empty_history(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_session(monkeypatch)
    account = SimpleNamespace(name="Main", currency="EUR")
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=account))
    monkeypatch.setattr(handlers, "get_recent_transactions", AsyncMock(return_value=[]))
    monkeypatch.setattr(handlers, "get_user_display_currency", AsyncMock(return_value="EUR"))
    msg = message("/history")

    await handlers.history_handler(msg)

    assert "Операций пока нет" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_history_handler_lists_transactions(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_session(monkeypatch)
    account = SimpleNamespace(name="Main", currency="EUR")
    transaction = SimpleNamespace(
        kind="income",
        amount=Decimal("100.00"),
        category="Salary",
    )
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=account))
    monkeypatch.setattr(
        handlers,
        "get_recent_transactions",
        AsyncMock(return_value=[transaction]),
    )
    monkeypatch.setattr(handlers, "get_user_display_currency", AsyncMock(return_value="EUR"))
    monkeypatch.setattr(handlers, "get_conversion_rate", AsyncMock(return_value=Decimal("1")))
    msg = message("/history")

    await handlers.history_handler(msg)

    assert "+100.00 EUR" in msg.answer.await_args.args[0]
    assert "Salary" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_history_handler_ignores_message_without_sender() -> None:
    msg = message("/history", sender_id=None)

    await handlers.history_handler(msg)

    msg.answer.assert_not_awaited()


@pytest.mark.asyncio
async def test_balance_handler_ignores_message_without_sender() -> None:
    msg = message("/balance", sender_id=None)

    await handlers.balance_handler(msg)

    msg.answer.assert_not_awaited()


@pytest.mark.asyncio
async def test_account_handler_ignores_missing_sender() -> None:
    msg = message("/account EUR Main", sender_id=None)

    await handlers.account_handler(msg)

    msg.answer.assert_not_awaited()


@pytest.mark.asyncio
async def test_account_handler_ignores_missing_text() -> None:
    msg = message(None)

    await handlers.account_handler(msg)

    msg.answer.assert_not_awaited()


@pytest.mark.asyncio
async def test_transaction_handler_ignores_missing_text() -> None:
    msg = message(None)

    await handlers._transaction_handler(msg, "income")

    msg.answer.assert_not_awaited()


@pytest.mark.asyncio
async def test_transaction_handler_saves_income_without_category(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = patch_session(monkeypatch)
    account = SimpleNamespace(currency="EUR")
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=account))
    save_transaction = AsyncMock()
    monkeypatch.setattr(handlers, "add_transaction", save_transaction)
    monkeypatch.setattr(handlers, "get_user_display_currency", AsyncMock(return_value="EUR"))
    monkeypatch.setattr(
        handlers, "convert_amount_for_display", AsyncMock(return_value=Decimal("100.00"))
    )
    msg = message("/income 100")

    await handlers._transaction_handler(msg, "income")

    save_transaction.assert_awaited_once_with(
        session,
        account,
        "income",
        Decimal("100"),
        None,
        None,
    )
    assert "Доход сохранён: +100.00 EUR" in msg.answer.await_args.args[0]
    assert "Без категории" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_income_handler_delegates_to_transaction_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transaction_handler = AsyncMock()
    monkeypatch.setattr(handlers, "_transaction_handler", transaction_handler)
    msg = message("/income 100")

    await handlers.income_handler(msg)

    transaction_handler.assert_awaited_once_with(msg, "income")


@pytest.mark.asyncio
async def test_expense_handler_delegates_to_transaction_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transaction_handler = AsyncMock()
    monkeypatch.setattr(handlers, "_transaction_handler", transaction_handler)
    msg = message("/expense 100")

    await handlers.expense_handler(msg)

    transaction_handler.assert_awaited_once_with(msg, "expense")


@pytest.mark.asyncio
async def test_history_handler_formats_expense_without_category(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    patch_session(monkeypatch)
    account = SimpleNamespace(name="Main", currency="EUR")
    transaction = SimpleNamespace(
        kind="expense",
        amount=Decimal("10.00"),
        category=None,
    )
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=account))
    monkeypatch.setattr(
        handlers,
        "get_recent_transactions",
        AsyncMock(return_value=[transaction]),
    )
    monkeypatch.setattr(handlers, "get_user_display_currency", AsyncMock(return_value="EUR"))
    monkeypatch.setattr(handlers, "get_conversion_rate", AsyncMock(return_value=1.0))
    msg = message("/history")

    await handlers.history_handler(msg)

    assert "−10.00 EUR" in msg.answer.await_args.args[0]
    assert "Без категории" in msg.answer.await_args.args[0]



@pytest.mark.asyncio
async def test_transaction_handler_falls_back_when_exchange_rate_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    patch_session(monkeypatch)
    account = SimpleNamespace(currency="EUR")
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=account))
    monkeypatch.setattr(handlers, "get_user_display_currency", AsyncMock(return_value="RUB"))
    monkeypatch.setattr(handlers, "add_transaction", AsyncMock())
    monkeypatch.setattr(handlers, "convert_amount_for_display", AsyncMock(return_value=None))
    msg = message("/expense 25 Food")

    await handlers._transaction_handler(msg, "expense")

    assert "−25.00 EUR" in msg.answer.await_args.args[0]
    assert "Курс конвертации сейчас недоступен" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_balance_handler_falls_back_when_exchange_rate_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    patch_session(monkeypatch)
    account = SimpleNamespace(name="Main", currency="EUR")
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=account))
    monkeypatch.setattr(
        handlers, "calculate_balance", AsyncMock(return_value=Decimal("125.00"))
    )
    monkeypatch.setattr(handlers, "get_user_display_currency", AsyncMock(return_value="RUB"))
    monkeypatch.setattr(handlers, "convert_amount_for_display", AsyncMock(return_value=None))
    msg = message("/balance")

    await handlers.balance_handler(msg)

    assert "125.00 EUR" in msg.answer.await_args.args[0]
    assert "Курс конвертации сейчас недоступен" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_history_handler_falls_back_when_exchange_rate_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    patch_session(monkeypatch)
    account = SimpleNamespace(name="Main", currency="EUR")
    transaction = SimpleNamespace(kind="expense", amount=Decimal("10.00"), category="Food")
    monkeypatch.setattr(handlers, "get_user_account", AsyncMock(return_value=account))
    monkeypatch.setattr(
        handlers, "get_recent_transactions", AsyncMock(return_value=[transaction])
    )
    monkeypatch.setattr(handlers, "get_user_display_currency", AsyncMock(return_value="RUB"))
    monkeypatch.setattr(handlers, "get_conversion_rate", AsyncMock(return_value=None))
    msg = message("/history")

    await handlers.history_handler(msg)

    assert "−10.00 EUR" in msg.answer.await_args.args[0]
    assert "Курс конвертации сейчас недоступен" in msg.answer.await_args.args[0]
