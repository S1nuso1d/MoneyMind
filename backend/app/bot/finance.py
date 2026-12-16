from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency import get_conversion_rate
from app.core.currency_codes import (
    normalize_currency_code,
    quantize_currency_amount,
    validate_currency_amount,
)
from app.models import Account, Transaction, User


async def get_user_account(
    session: AsyncSession,
    telegram_id: int,
) -> Account | None:
    """Return the first account belonging to a Telegram user."""
    user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    if user is None:
        return None

    return await session.scalar(
        select(Account)
        .where(Account.user_id == user.id)
        .order_by(Account.created_at, Account.id)
        .limit(1)
    )


async def create_user_account(
    session: AsyncSession,
    telegram_id: int,
    name: str,
    currency: str,
) -> Account:
    """Create the first account for a Telegram user."""
    currency = normalize_currency_code(currency)
    user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    if user is None:
        raise LookupError("User is not registered. Send /start first.")

    existing = await session.scalar(
        select(Account.id).where(Account.user_id == user.id).limit(1)
    )
    if existing is not None:
        raise ValueError(
            "The first account already exists. Add additional accounts in the MoneyMind Mini App."
        )

    user.display_currency = currency
    account = Account(user_id=user.id, name=name, currency=currency)
    session.add(account)
    await session.flush()
    return account


async def add_transaction(
    session: AsyncSession,
    account: Account,
    kind: str,
    amount: Decimal,
    category: str | None = None,
    description: str | None = None,
) -> Transaction:
    """Persist an income or expense against an account."""
    if kind not in {"income", "expense"}:
        raise ValueError("Transaction kind must be income or expense.")
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Amount must be a positive finite number.")
    validate_currency_amount(amount, account.currency)

    transaction = Transaction(
        account_id=account.id,
        kind=kind,
        amount=amount,
        category=category,
        description=description,
    )
    session.add(transaction)
    await session.flush()
    return transaction


async def calculate_balance(session: AsyncSession, account: Account) -> Decimal:
    """Calculate an account balance from its opening balance and transactions."""
    transactions = await session.scalars(
        select(Transaction).where(Transaction.account_id == account.id)
    )
    balance = account.opening_balance
    for transaction in transactions:
        if transaction.kind == "income":
            balance += transaction.amount
        else:
            balance -= transaction.amount
    return balance


async def get_recent_transactions(
    session: AsyncSession,
    account: Account,
    limit: int = 10,
) -> list[Transaction]:
    """Return the newest transactions for an account."""
    result = await session.scalars(
        select(Transaction)
        .where(Transaction.account_id == account.id)
        .order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
        .limit(limit)
    )
    return list(result.all())


async def get_user_display_currency(
    session: AsyncSession,
    telegram_id: int,
) -> str:
    """Return the user's preferred currency for financial summaries."""
    user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    return user.display_currency if user is not None else "RUB"


async def convert_amount_for_display(
    session: AsyncSession,
    amount: Decimal,
    source_currency: str,
    display_currency: str,
) -> Decimal | None:
    """Convert for display using the shared persistent cache, never changing stored money."""
    if source_currency.strip().upper() == display_currency.strip().upper():
        return amount

    rate = await get_conversion_rate(session, source_currency, display_currency)
    if rate is None:
        return None
    return quantize_currency_amount(amount / rate, display_currency)
