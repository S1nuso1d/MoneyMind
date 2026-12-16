from decimal import Decimal, InvalidOperation

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from app.bot.finance import (
    add_transaction,
    calculate_balance,
    convert_amount_for_display,
    create_user_account,
    get_recent_transactions,
    get_user_account,
    get_user_display_currency,
)
from app.bot.users import get_or_create_user
from app.core.config import settings
from app.core.currency import get_conversion_rate
from app.core.currency_codes import format_currency_amount, normalize_currency_code
from app.db.session import AsyncSessionFactory

router = Router(name="moneymind")


def _webapp_keyboard() -> InlineKeyboardMarkup | None:
    """Build a Telegram Mini App button only for a configured HTTPS URL."""
    url = settings.telegram_webapp_url
    if not url or not url.startswith("https://"):
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💰 Открыть MoneyMind",
                    web_app=WebAppInfo(url=url),
                )
            ]
        ]
    )


@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    """Register the Telegram account and show the MoneyMind welcome screen."""
    if message.from_user is None:
        return

    async with AsyncSessionFactory() as session:
        await get_or_create_user(session, message.from_user.id)
        await session.commit()

    welcome = (
        "👋 <b>Добро пожаловать в MoneyMind!</b>\n\n"
        "Твои финансы — под контролем.\n"
        "Учитывай доходы и расходы, следи за бюджетом и понимай, "
        "куда уходят деньги.\n\n"
        "💸 <b>В MoneyMind ты сможешь:</b>\n"
        "• записывать доходы и расходы;\n"
        "• управлять счетами и категориями;\n"
        "• контролировать бюджет;\n"
        "• изучать статистику и финансовые привычки.\n\n"
        "Начни с главного — открой своё финансовое пространство 🚀"
    )
    keyboard = _webapp_keyboard()
    if keyboard is None:
        welcome += (
            "\n\n<i>Кнопка открытия приложения появится после настройки "
            "публичного HTTPS-адреса Mini App.</i>"
        )

    await message.answer(
        welcome,
        reply_markup=keyboard,
        parse_mode="HTML",
    )


@router.message(Command("account"))
async def account_handler(message: Message) -> None:
    """Create the user's first financial account."""
    if message.from_user is None or message.text is None:
        return

    parts = message.text.split(maxsplit=2)
    if len(parts) != 3:
        await message.answer(
            "Формат: /account RUB Основной счёт\n"
            "Укажи трёхбуквенный код валюты и название счёта."
        )
        return

    name = parts[2].strip()
    try:
        currency = normalize_currency_code(parts[1])
    except ValueError:
        await message.answer(
            "Укажи действующий код валюты ISO 4217. Пример: /account EUR Main account"
        )
        return
    if not name:
        await message.answer("Укажи название счёта. Пример: /account EUR Main account")
        return

    async with AsyncSessionFactory() as session:
        try:
            account = await create_user_account(
                session,
                message.from_user.id,
                name,
                currency,
            )
            display_currency = await get_user_display_currency(session, message.from_user.id)
            await session.commit()
        except (LookupError, ValueError) as exc:
            await session.rollback()
            await message.answer(str(exc))
            return

    await message.answer(
        f"Счёт «{account.name}» создан. Валюта счёта: {account.currency}. "
        f"Валюта отображения: {display_currency}."
    )


def _parse_amount(raw_amount: str) -> Decimal:
    """Parse a positive amount supported by NUMERIC(19, 4)."""
    try:
        amount = Decimal(raw_amount.replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError("Не удалось распознать сумму.") from exc

    if not amount.is_finite() or amount <= 0:
        raise ValueError("Сумма должна быть положительным числом.")
    if amount.as_tuple().exponent < -4 or amount.adjusted() > 14:
        raise ValueError("Допустимо не более 15 цифр до запятой и 4 после неё.")
    return amount


async def _transaction_handler(message: Message, kind: str) -> None:
    if message.from_user is None or message.text is None:
        return

    parts = message.text.split(maxsplit=3)
    if len(parts) < 2:
        command = "/income" if kind == "income" else "/expense"
        await message.answer(
            f"Формат: {command} 1250 Продукты Покупки в магазине"
        )
        return

    try:
        amount = _parse_amount(parts[1])
    except ValueError as exc:
        await message.answer(str(exc))
        return

    category = parts[2].strip() if len(parts) >= 3 else None
    description = parts[3].strip() if len(parts) == 4 else None
    if category == "":
        category = None
    if description == "":
        description = None

    async with AsyncSessionFactory() as session:
        account = await get_user_account(session, message.from_user.id)
        if account is None:
            await message.answer("Сначала создай счёт: /account RUB Основной счёт")
            return

        try:
            await add_transaction(session, account, kind, amount, category, description)
        except ValueError as exc:
            await message.answer(str(exc))
            return
        display_currency = await get_user_display_currency(session, message.from_user.id)
        await session.commit()
        display_amount = await convert_amount_for_display(
            session, amount, account.currency, display_currency
        )
    label = "Доход" if kind == "income" else "Расход"
    sign = "+" if kind == "income" else "−"
    if display_amount is None:
        amount_text = format_currency_amount(amount, account.currency)
        rate_note = "\nКурс конвертации сейчас недоступен."
    else:
        amount_text = format_currency_amount(display_amount, display_currency)
        rate_note = ""
    await message.answer(
        f"{label} сохранён: {sign}{amount_text}{rate_note}\n"
        f"Категория: {category or 'Без категории'}"
    )


@router.message(Command("income"))
async def income_handler(message: Message) -> None:
    """Record an income transaction."""
    await _transaction_handler(message, "income")


@router.message(Command("expense"))
async def expense_handler(message: Message) -> None:
    """Record an expense transaction."""
    await _transaction_handler(message, "expense")


@router.message(Command("balance"))
async def balance_handler(message: Message) -> None:
    """Show the current balance of the user's first account."""
    if message.from_user is None:
        return

    async with AsyncSessionFactory() as session:
        account = await get_user_account(session, message.from_user.id)
        if account is None:
            await message.answer("Счёт ещё не создан. Используй /account RUB Основной счёт.")
            return
        balance = await calculate_balance(session, account)
        display_currency = await get_user_display_currency(session, message.from_user.id)
        display_balance = await convert_amount_for_display(
            session, balance, account.currency, display_currency
        )
    if display_balance is None:
        balance_text = format_currency_amount(balance, account.currency)
        rate_note = "\nКурс конвертации сейчас недоступен."
    else:
        balance_text = format_currency_amount(display_balance, display_currency)
        rate_note = ""
    await message.answer(
        f"Баланс «{account.name}»: {balance_text}{rate_note}"
    )


@router.message(Command("history"))
async def history_handler(message: Message) -> None:
    """Show the ten newest transactions from the user's first account."""
    if message.from_user is None:
        return

    async with AsyncSessionFactory() as session:
        account = await get_user_account(session, message.from_user.id)
        if account is None:
            await message.answer("Сначала создай счёт: /account RUB Основной счёт")
            return
        transactions = await get_recent_transactions(session, account)
        display_currency = await get_user_display_currency(session, message.from_user.id)
        rate = (
            await get_conversion_rate(session, account.currency, display_currency)
            if transactions
            else Decimal("1")
        )

    if not transactions:
        await message.answer("Операций пока нет. Добавь первую командой /income или /expense.")
        return

    lines = ["Последние операции:"]
    for transaction in transactions:
        sign = "+" if transaction.kind == "income" else "−"
        category = transaction.category or "Без категории"
        if rate is None:
            amount_text = format_currency_amount(transaction.amount, account.currency)
        else:
            converted = transaction.amount / Decimal(str(rate))
            amount_text = format_currency_amount(converted, display_currency)
        lines.append(f"{sign}{amount_text} · {category}")
    if rate is None:
        lines.append("Курс конвертации сейчас недоступен.")
    await message.answer("\n".join(lines))


@router.message(Command("help"))
async def help_handler(message: Message) -> None:
    """Describe the bot's available commands."""
    await message.answer(
        "Команды MoneyMind:\n"
        "/start — приветствие и открытие приложения\n"
        "/account RUB Основной счёт — создать счёт\n"
        "/income 1200 Зарплата — добавить доход\n"
        "/expense 350 Продукты — добавить расход\n"
        "/balance — посмотреть баланс\n"
        "/history — последние 10 операций\n"
        "/help — список команд"
    )
