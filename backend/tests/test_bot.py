from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import SecretStr

from app.bot import handlers, main
from app.bot.handlers import help_handler, router, start_handler
from app.bot.main import create_dispatcher, run_bot
from app.bot.users import get_or_create_user


class FakeSession:
    async def __aenter__(self) -> "FakeSession":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def commit(self) -> None:
        return None


@pytest.mark.asyncio
async def test_start_handler_registers_user_and_sends_welcome(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    register_user = AsyncMock()
    monkeypatch.setattr(handlers, "get_or_create_user", register_user)
    monkeypatch.setattr(handlers, "AsyncSessionFactory", FakeSession)

    message = SimpleNamespace(
        from_user=SimpleNamespace(id=123456),
        answer=AsyncMock(),
    )

    await start_handler(message)

    register_user.assert_awaited_once()
    assert register_user.await_args.args[1] == 123456
    message.answer.assert_awaited_once()
    assert "MoneyMind" in message.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_start_handler_ignores_message_without_sender() -> None:
    message = SimpleNamespace(from_user=None, answer=AsyncMock())

    await start_handler(message)

    message.answer.assert_not_awaited()


@pytest.mark.asyncio
async def test_help_handler_sends_command_list() -> None:
    message = SimpleNamespace(answer=AsyncMock())

    await help_handler(message)

    message.answer.assert_awaited_once()
    assert "/start" in message.answer.await_args.args[0]
    assert "/help" in message.answer.await_args.args[0]


def test_create_dispatcher_includes_bot_router() -> None:
    dispatcher = create_dispatcher()

    assert dispatcher.sub_routers == [router]


@pytest.mark.asyncio
async def test_run_bot_requires_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main.settings, "telegram_bot_token", None)

    with pytest.raises(RuntimeError, match="TELEGRAM_BOT_TOKEN"):
        await run_bot()


@pytest.mark.asyncio
async def test_run_bot_starts_polling_and_closes_session(monkeypatch: pytest.MonkeyPatch) -> None:
    close = AsyncMock()
    start_polling = AsyncMock()
    set_chat_menu_button = AsyncMock()
    set_my_commands = AsyncMock()
    fake_bot = SimpleNamespace(session=SimpleNamespace(close=close))
    fake_dispatcher = SimpleNamespace(start_polling=start_polling)

    class FakeBot:
        def __init__(self, *, token: str) -> None:
            assert token == "123456:TEST_TOKEN"
            self.session = fake_bot.session
            self.set_chat_menu_button = set_chat_menu_button
            self.set_my_commands = set_my_commands

    monkeypatch.setattr(main.settings, "telegram_bot_token", SecretStr("123456:TEST_TOKEN"))
    monkeypatch.setattr(main.settings, "telegram_webapp_url", None)
    monkeypatch.setattr(main, "Bot", FakeBot)
    monkeypatch.setattr(main, "create_dispatcher", lambda: fake_dispatcher)

    await run_bot()

    set_chat_menu_button.assert_awaited_once()
    set_my_commands.assert_awaited_once()
    start_polling.assert_awaited_once()
    close.assert_awaited_once()


def test_main_runs_async_entry_point(monkeypatch: pytest.MonkeyPatch) -> None:
    run = AsyncMock()

    def fake_run(coroutine: object) -> None:
        coroutine.close()  # type: ignore[attr-defined]

    monkeypatch.setattr(main, "run_bot", run)
    monkeypatch.setattr(main.asyncio, "run", fake_run)

    main.main()

    run.assert_called_once()


@pytest.mark.asyncio
async def test_run_bot_rejects_blank_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main.settings, "telegram_bot_token", SecretStr("   "))

    with pytest.raises(RuntimeError, match="TELEGRAM_BOT_TOKEN"):
        await run_bot()


@pytest.mark.asyncio
async def test_get_or_create_user_initializes_notification_preferences() -> None:
    user = SimpleNamespace(id="user-id")
    session = SimpleNamespace(
        execute=AsyncMock(),
        scalar=AsyncMock(return_value=user),
    )

    result = await get_or_create_user(session, 987654321)

    assert result is user
    assert session.execute.await_count == 2
    preference_insert = session.execute.await_args_list[1].args[0]
    assert "notification_preferences" in str(preference_insert)
    assert "ON CONFLICT" in str(preference_insert.compile(dialect=__import__(
        "sqlalchemy.dialects.postgresql", fromlist=["dialect"]
    ).dialect()))


@pytest.mark.asyncio
async def test_get_or_create_user_raises_if_user_cannot_be_loaded() -> None:
    session = SimpleNamespace(
        execute=AsyncMock(),
        scalar=AsyncMock(return_value=None),
    )

    with pytest.raises(RuntimeError, match="registration failed"):
        await get_or_create_user(session, 987654321)

    session.execute.assert_awaited_once()
    session.scalar.assert_awaited_once()
