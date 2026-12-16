import asyncio
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError

from app.api.routes.planning import (
    budget_read,
    collect_spending_anomalies,
    period_bounds,
)
from app.db.session import AsyncSessionFactory
from app.models import (
    Account,
    Budget,
    NotificationDelivery,
    NotificationPreference,
    RecurringPayment,
    Transaction,
    User,
)

logger = logging.getLogger(__name__)
POLL_INTERVAL_SECONDS = 300


async def _acquire_event_lock(session, event_key: str) -> bool:
    """Acquire a transaction-scoped PostgreSQL lock for one notification event.

    The lock is held until the delivery ledger is committed. A second worker
    skips the same event while the first worker is sending it, preventing
    concurrent duplicate Telegram messages.
    """
    acquired = await session.scalar(
        select(
            func.pg_try_advisory_xact_lock(
                func.hashtextextended(event_key, 0)
            )
        )
    )
    return bool(acquired)


async def dispatch_due_payment_reminders(bot: Bot) -> int:
    """Send due-payment reminders once per user, payment and due date."""
    sent_count = 0
    async with AsyncSessionFactory() as session:
        recipients = (
            await session.execute(
                select(User, NotificationPreference)
                .join(NotificationPreference, NotificationPreference.user_id == User.id)
                .where(
                    NotificationPreference.enabled.is_(True),
                )
            )
        ).all()

        for user, preferences in recipients:
            try:
                local_today = datetime.now(ZoneInfo(preferences.timezone)).date()
            except ZoneInfoNotFoundError:
                logger.warning(
                    "Skipping reminders for user %s: invalid timezone %s",
                    user.id,
                    preferences.timezone,
                )
                continue

            if preferences.payment_reminders:
                reminder_date = local_today + timedelta(days=preferences.days_before_payment)
                payments = (
                    await session.execute(
                        select(RecurringPayment, Account)
                        .join(Account, Account.id == RecurringPayment.account_id)
                        .where(
                            RecurringPayment.user_id == user.id,
                            RecurringPayment.is_active.is_(True),
                            RecurringPayment.next_due_date <= reminder_date,
                        )
                    )
                ).all()

                for payment, account in payments:
                    event_key = (
                        f"payment-reminder:{payment.id}:{payment.next_due_date.isoformat()}"
                    )
                    if not await _acquire_event_lock(session, event_key):
                        continue
                    delivered = await session.scalar(
                        select(NotificationDelivery.id).where(
                            NotificationDelivery.user_id == user.id,
                            NotificationDelivery.event_key == event_key,
                        )
                    )
                    if delivered is not None:
                        continue

                    balance_delta = await session.scalar(
                        select(
                            func.coalesce(
                                func.sum(
                                    case(
                                        (Transaction.kind == "income", Transaction.amount),
                                        else_=-Transaction.amount,
                                    )
                                ),
                                0,
                            )
                        ).where(
                            Transaction.account_id == account.id,
                            Transaction.occurred_at <= datetime.now(UTC),
                        )
                    )
                    current_balance = account.opening_balance + Decimal(
                        balance_delta or 0
                    )
                    projected_balance = (
                        current_balance + payment.amount
                        if payment.kind == "income"
                        else current_balance - payment.amount
                    )
                    due_label = payment.next_due_date.strftime("%d.%m.%Y")
                    days_until_due = (payment.next_due_date - local_today).days
                    if days_until_due < 0:
                        day_label = f"просрочен на {abs(days_until_due)} дн."
                    elif days_until_due == 0:
                        day_label = "сегодня"
                    else:
                        day_label = f"через {days_until_due} дн."
                    title = (
                        "Напоминание о поступлении"
                        if payment.kind == "income"
                        else "Напоминание о платеже"
                    )
                    instruction = (
                        "Проверьте ожидаемое поступление."
                        if payment.kind == "income"
                        else "Проверьте, что на счёте достаточно средств."
                    )
                    message = (
                        f"⏰ {title}\n\n"
                        f"{payment.name}: {payment.amount:.2f} {account.currency}\n"
                        f"Срок: {due_label} ({day_label}).\n"
                        f"Баланс сейчас: {current_balance:.2f} {account.currency}.\n"
                        f"После события: {projected_balance:.2f} {account.currency}.\n"
                        f"{instruction}"
                    )
                    try:
                        await bot.send_message(user.telegram_id, message)
                    except TelegramAPIError:
                        logger.exception(
                            "Could not deliver payment reminder to Telegram user %s",
                            user.telegram_id,
                        )
                        continue

                    session.add(
                        NotificationDelivery(user_id=user.id, event_key=event_key)
                    )
                    try:
                        await session.commit()
                        sent_count += 1
                    except IntegrityError:
                        await session.rollback()
                        logger.info("Duplicate notification claim ignored: %s", event_key)

            if preferences.budget_warnings:
                budgets = (
                    await session.execute(
                        select(Budget).where(
                            Budget.user_id == user.id,
                            Budget.is_active.is_(True),
                        )
                    )
                ).scalars().all()
                for budget in budgets:
                    current = await budget_read(
                        budget,
                        user,
                        session,
                        as_of=local_today,
                        timezone_name=preferences.timezone,
                    )
                    if current.usage_percent < 80:
                        continue
                    period_start, _ = period_bounds(
                        budget.starts_on, budget.period, local_today
                    )
                    event_key = (
                        f"budget-warning:{budget.id}:{period_start.isoformat()}:80"
                    )
                    if not await _acquire_event_lock(session, event_key):
                        continue
                    delivered = await session.scalar(
                        select(NotificationDelivery.id).where(
                            NotificationDelivery.user_id == user.id,
                            NotificationDelivery.event_key == event_key,
                        )
                    )
                    if delivered is not None:
                        continue
                    message = (
                        f"📊 Бюджет почти исчерпан: {budget.category}\n\n"
                        f"Потрачено {current.spent:.2f} {budget.currency} "
                        f"из {budget.amount:.2f} {budget.currency} "
                        f"({current.usage_percent:.1f}%).\n"
                        f"Остаток: {current.remaining:.2f} {budget.currency}."
                    )
                    try:
                        await bot.send_message(user.telegram_id, message)
                    except TelegramAPIError:
                        logger.exception(
                            "Could not deliver budget warning to Telegram user %s",
                            user.telegram_id,
                        )
                        continue
                    session.add(
                        NotificationDelivery(user_id=user.id, event_key=event_key)
                    )
                    try:
                        await session.commit()
                        sent_count += 1
                    except IntegrityError:
                        await session.rollback()
                        logger.info("Duplicate notification claim ignored: %s", event_key)

            if preferences.anomaly_alerts:
                alerts = await collect_spending_anomalies(
                    user, session, local_today, timezone_name=preferences.timezone
                )
                for alert in alerts:
                    category = str(alert["category"])
                    currency = str(alert["currency"])
                    event_key = (
                        f"spending-anomaly:{local_today.isoformat()}:"
                        f"{currency}:{category}"
                    )
                    if not await _acquire_event_lock(session, event_key):
                        continue
                    delivered = await session.scalar(
                        select(NotificationDelivery.id).where(
                            NotificationDelivery.user_id == user.id,
                            NotificationDelivery.event_key == event_key,
                        )
                    )
                    if delivered is not None:
                        continue
                    message = (
                        f"📈 Необычный рост расходов: {category}\n\n"
                        f"За 7 дней: {Decimal(str(alert['recent_7_days'])):.2f} {currency}\n"
                        f"Обычный недельный уровень: "
                        f"{Decimal(str(alert['baseline_weekly'])):.2f} {currency}\n"
                        f"Рост: {Decimal(str(alert['increase_percent'])):.1f}%.\n"
                        "Это статистический сигнал — проверьте операции."
                    )
                    try:
                        await bot.send_message(user.telegram_id, message)
                    except TelegramAPIError:
                        logger.exception(
                            "Could not deliver spending alert to Telegram user %s",
                            user.telegram_id,
                        )
                        continue
                    session.add(
                        NotificationDelivery(user_id=user.id, event_key=event_key)
                    )
                    try:
                        await session.commit()
                        sent_count += 1
                    except IntegrityError:
                        await session.rollback()
                        logger.info("Duplicate notification claim ignored: %s", event_key)

    return sent_count


async def notification_loop(bot: Bot) -> None:
    """Run the notification worker alongside Telegram long polling."""
    while True:
        try:
            count = await dispatch_due_payment_reminders(bot)
            if count:
                logger.info("Delivered %s MoneyMind payment reminders", count)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("MoneyMind notification worker iteration failed")
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
