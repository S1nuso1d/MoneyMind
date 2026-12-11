import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.mark.asyncio
async def test_postgres_connection_and_async_session() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    try:
        async with engine.connect() as connection:
            result = await connection.scalar(text("SELECT 1"))

        assert result == 1

        async with session_factory() as session:
            database_name = await session.scalar(text("SELECT current_database()"))

        assert database_name == "moneymind_test"
    finally:
        await engine.dispose()
