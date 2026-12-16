import asyncio
from contextlib import suppress

from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand, MenuButtonCommands, MenuButtonWebApp, WebAppInfo

from app.bot.handlers import router
from app.bot.notifications import notification_loop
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
    worker_task = asyncio.create_task(notification_loop(bot))
    try:
        webapp_url = settings.telegram_webapp_url
        if webapp_url and webapp_url.startswith("https://"):
            await bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="Открыть MoneyMind",
                    web_app=WebAppInfo(url=webapp_url),
                )
            )
        else:
            await bot.set_chat_menu_button(menu_button=MenuButtonCommands())

        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Открыть MoneyMind"),
                BotCommand(command="help", description="Список команд"),
                BotCommand(command="account", description="Создать счёт"),
                BotCommand(command="income", description="Добавить доход"),
                BotCommand(command="expense", description="Добавить расход"),
                BotCommand(command="balance", description="Посмотреть баланс"),
                BotCommand(command="history", description="История операций"),
            ]
        )
        await dispatcher.start_polling(bot)
    finally:
        worker_task.cancel()
        with suppress(asyncio.CancelledError):
            await worker_task
        await bot.session.close()


def main() -> None:
    asyncio.run(run_bot())


if __name__ == "__main__":
    main()
