from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.db import session as db_session


class FakeSession:
    pass


class FakeSessionContext:
    def __init__(self, session: FakeSession) -> None:
        self.session = session
        self.entered = False
        self.exited = False

    async def __aenter__(self) -> FakeSession:
        self.entered = True
        return self.session

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: Any,
    ) -> None:
        self.exited = True


@pytest.mark.asyncio
async def test_get_db_session_yields_session_and_closes_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = FakeSession()
    context = FakeSessionContext(session)
    monkeypatch.setattr(db_session, "AsyncSessionFactory", lambda: context)

    dependency: AsyncIterator[FakeSession] = db_session.get_db_session()

    yielded_session = await anext(dependency)

    assert yielded_session is session
    assert context.entered is True
    assert context.exited is False

    await dependency.aclose()

    assert context.exited is True


@pytest.mark.asyncio
async def test_get_db_session_closes_context_after_consumer_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = FakeSessionContext(FakeSession())
    monkeypatch.setattr(db_session, "AsyncSessionFactory", lambda: context)
    dependency = db_session.get_db_session()

    await anext(dependency)

    with pytest.raises(RuntimeError, match="consumer failed"):
        await dependency.athrow(RuntimeError("consumer failed"))

    assert context.exited is True
