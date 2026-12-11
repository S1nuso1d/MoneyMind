import asyncio

from aiogram import Bot, Dispatcher

from app.bot.handlers import router
from app.core.config import settings


def create_dispatcher() -> Dispatcher:
    """Build the Telegram update dispatcher."""
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    return dispatcher


async def run_bot() -> None:
    """Start long polling for Telegram updates."""
    token = settings.telegram_bot_token
    if token is None or not token.get_secret_value().strip():
        raise RuntimeError("TELEGRAM_BOT_TOKEN must be configured to start the bot.")

    bot = Bot(token=token.get_secret_value())
    dispatcher = create_dispatcher()
    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


def main() -> None:
    asyncio.run(run_bot())


if __name__ == "__main__":
    main()
