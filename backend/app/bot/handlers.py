from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from app.bot.users import get_or_create_user
from app.db.session import AsyncSessionFactory

router = Router(name="moneymind")


@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    """Register the Telegram account and show the welcome message."""
    if message.from_user is None:
        return

    async with AsyncSessionFactory() as session:
        await get_or_create_user(session, message.from_user.id)
        await session.commit()

    await message.answer(
        "Привет! Я MoneyMind — помощник для управления личными финансами.\n\n"
        "Здесь ты сможешь учитывать доходы и расходы, следить за бюджетом "
        "и анализировать свои финансы.\n\n"
        "Пока мы настраиваем основные функции. Используй /help, чтобы узнать "
        "о доступных командах."
    )


@router.message(Command("help"))
async def help_handler(message: Message) -> None:
    """Describe the bot's available commands."""
    await message.answer(
        "Команды MoneyMind:\n"
        "/start — регистрация и приветствие\n"
        "/help — список доступных команд"
    )
