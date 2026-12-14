import os
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.bot.users import get_or_create_user
from app.bot.finance import calculate_balance
from app.models import Account, Transaction, User


@pytest.mark.asyncio
async def test_postgres_connection_and_user_persistence() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    try:
        async with engine.connect() as connection:
            result = await connection.scalar(text("SELECT 1"))
            database_name = await connection.scalar(text("SELECT current_database()"))

        assert result == 1
        assert database_name == "moneymind_test"

        telegram_id = 10_000_000_000_000 + uuid4().int % 1_000_000_000_000

        async with session_factory() as session:
            user = await get_or_create_user(session, telegram_id)
            await session.commit()
            await session.refresh(user)

            assert user.id is not None
            assert user.created_at.tzinfo is not None
            assert user.updated_at.tzinfo is not None

            account = Account(
                user_id=user.id,
                name="Main account",
                currency="EUR",
                opening_balance=Decimal("1250.5000"),
            )
            session.add(account)
            await session.commit()
            await session.refresh(account)

            assert account.id is not None
            assert account.opening_balance == Decimal("1250.5000")
            assert account.created_at.tzinfo is not None
            assert account.updated_at.tzinfo is not None

            transaction = Transaction(
                account_id=account.id,
                kind="income",
                amount=Decimal("100.2500"),
                category="Salary",
                description="Monthly salary",
            )
            session.add(transaction)
            await session.commit()
            await session.refresh(transaction)

            assert transaction.id is not None
            assert transaction.amount == Decimal("100.2500")
            assert transaction.kind == "income"
            assert transaction.occurred_at.tzinfo is not None

        async with session_factory() as session:
            persisted_account = await session.get(Account, account.id)
            assert persisted_account is not None
            balance = await calculate_balance(session, persisted_account)
            assert balance == Decimal("1350.7500")

        async with session_factory() as session:
            existing_user = await get_or_create_user(session, telegram_id)
            assert existing_user.id == user.id

        async with session_factory() as session:
            session.add(User(telegram_id=telegram_id))
            with pytest.raises(IntegrityError):
                await session.commit()
    finally:
        await engine.dispose()
