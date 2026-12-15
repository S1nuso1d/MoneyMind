from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.bot.finance import (
    add_transaction,
    calculate_balance,
    create_user_account,
    get_recent_transactions,
    get_user_account,
)


@pytest.mark.asyncio
async def test_get_user_account_returns_none_when_user_is_missing() -> None:
    session = SimpleNamespace(scalar=AsyncMock(return_value=None))

    assert await get_user_account(session, 123) is None
    session.scalar.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_user_account_returns_first_account() -> None:
    account = SimpleNamespace(id=uuid4())
    session = SimpleNamespace(scalar=AsyncMock(side_effect=[SimpleNamespace(id=uuid4()), account]))

    assert await get_user_account(session, 123) is account
    assert session.scalar.await_count == 2


@pytest.mark.asyncio
async def test_create_user_account_requires_registered_user() -> None:
    session = SimpleNamespace(scalar=AsyncMock(return_value=None))

    with pytest.raises(LookupError, match="registered"):
        await create_user_account(session, 123, "Main", "EUR")


@pytest.mark.asyncio
async def test_create_user_account_rejects_second_account() -> None:
    user = SimpleNamespace(id=uuid4())
    session = SimpleNamespace(scalar=AsyncMock(side_effect=[user, uuid4()]))

    with pytest.raises(ValueError, match="already exists"):
        await create_user_account(session, 123, "Main", "EUR")


@pytest.mark.asyncio
async def test_create_user_account_persists_first_account() -> None:
    user = SimpleNamespace(id=uuid4(), display_currency="RUB")
    session = SimpleNamespace(
        scalar=AsyncMock(side_effect=[user, None]),
        add=Mock(),
        flush=AsyncMock(),
    )

    account = await create_user_account(session, 123, "Main", "EUR")

    assert account.user_id == user.id
    assert account.name == "Main"
    assert account.currency == "EUR"
    assert user.display_currency == "EUR"
    session.add.assert_called_once_with(account)
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_add_transaction_rejects_unknown_kind() -> None:
    session = SimpleNamespace(add=Mock(), flush=AsyncMock())
    account = SimpleNamespace(id=uuid4())

    with pytest.raises(ValueError, match="kind"):
        await add_transaction(session, account, "transfer", Decimal("1.00"))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "amount",
    [Decimal("0"), Decimal("-1"), Decimal("NaN"), Decimal("Infinity")],
)
async def test_add_transaction_rejects_invalid_amount(amount: Decimal) -> None:
    session = SimpleNamespace(add=AsyncMock(), flush=AsyncMock())
    account = SimpleNamespace(id=uuid4())

    with pytest.raises(ValueError, match="positive finite"):
        await add_transaction(session, account, "expense", amount)


@pytest.mark.asyncio
async def test_add_transaction_persists_valid_transaction() -> None:
    session = SimpleNamespace(add=AsyncMock(), flush=AsyncMock())
    account = SimpleNamespace(id=uuid4(), currency="EUR")

    transaction = await add_transaction(
        session,
        account,
        "expense",
        Decimal("12.3400"),
        "Food",
        "Lunch",
    )

    assert transaction.account_id == account.id
    assert transaction.kind == "expense"
    assert transaction.amount == Decimal("12.3400")
    assert transaction.category == "Food"
    assert transaction.description == "Lunch"
    session.add.assert_called_once_with(transaction)
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_calculate_balance_applies_income_and_expense() -> None:
    account = SimpleNamespace(id=uuid4(), opening_balance=Decimal("100.00"))
    transactions = [
        SimpleNamespace(kind="income", amount=Decimal("50.00")),
        SimpleNamespace(kind="expense", amount=Decimal("12.50")),
    ]
    session = SimpleNamespace(scalars=AsyncMock(return_value=transactions))

    balance = await calculate_balance(session, account)

    assert balance == Decimal("137.50")


@pytest.mark.asyncio
async def test_get_recent_transactions_returns_all_rows() -> None:
    account = SimpleNamespace(id=uuid4())
    transactions = [SimpleNamespace(id=uuid4()), SimpleNamespace(id=uuid4())]
    result = SimpleNamespace(all=lambda: transactions)
    session = SimpleNamespace(scalars=AsyncMock(return_value=result))

    assert await get_recent_transactions(session, account) == transactions
    session.scalars.assert_awaited_once()
