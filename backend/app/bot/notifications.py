import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.session import AsyncSessionFactory
from app.models import (
    Account,
    NotificationDelivery,
    NotificationPreference,
    RecurringPayment,
    User,
)

logger = logging.getLogger(__name__)
POLL_INTERVAL_SECONDS = 300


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
                    NotificationPreference.payment_reminders.is_(True),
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

            reminder_date = local_today + timedelta(days=preferences.days_before_payment)
            payments = (
                await session.execute(
                    select(RecurringPayment, Account)
                    .join(Account, Account.id == RecurringPayment.account_id)
                    .where(
                        RecurringPayment.user_id == user.id,
                        RecurringPayment.is_active.is_(True),
                        RecurringPayment.next_due_date == reminder_date,
                    )
                )
            ).all()

            for payment, account in payments:
                event_key = (
                    f"payment-reminder:{payment.id}:{payment.next_due_date.isoformat()}:"
                    f"{preferences.days_before_payment}"
                )
                delivered = await session.scalar(
                    select(NotificationDelivery.id).where(
                        NotificationDelivery.user_id == user.id,
                        NotificationDelivery.event_key == event_key,
                    )
                )
                if delivered is not None:
                    continue

                due_label = payment.next_due_date.strftime("%d.%m.%Y")
                day_label = (
                    "сегодня"
                    if preferences.days_before_payment == 0
                    else f"через {preferences.days_before_payment} дн."
                )
                message = (
                    f"⏰ Напоминание о платеже\n\n"
                    f"{payment.name}: {payment.amount:.2f} {account.currency}\n"
                    f"Срок: {due_label} ({day_label}).\n"
                    "Проверьте, что на счёте достаточно средств."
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
