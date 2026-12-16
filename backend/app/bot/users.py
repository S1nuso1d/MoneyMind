from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import NotificationPreference, User


async def get_or_create_user(session: AsyncSession, telegram_id: int) -> User:
    """Return the account for a Telegram ID, creating it only once.

    PostgreSQL's ON CONFLICT clause makes registration safe when Telegram
    delivers the same /start update more than once or concurrently.
    """
    statement = (
        insert(User)
        .values(telegram_id=telegram_id)
        .on_conflict_do_nothing(index_elements=[User.telegram_id])
    )
    await session.execute(statement)

    user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    if user is None:
        raise RuntimeError("Telegram user registration failed.")

    # Notification defaults must exist as soon as the user registers; the
    # background worker must not depend on the user opening the settings page.
    await session.execute(
        insert(NotificationPreference)
        .values(user_id=user.id)
        .on_conflict_do_nothing(index_elements=[NotificationPreference.user_id])
    )

    return user
