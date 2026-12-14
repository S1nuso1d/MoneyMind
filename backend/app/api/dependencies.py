from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.telegram_auth import unauthorized_init_data, validate_telegram_init_data
from app.db.session import get_db_session
from app.models import User

DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


async def get_current_telegram_user(
    session: DatabaseSession,
    init_data: Annotated[str | None, Header(alias="X-Telegram-Init-Data")] = None,
) -> User:
    """Authenticate a Telegram Mini App request and load its registered user."""
    if not init_data or settings.telegram_bot_token is None:
        raise unauthorized_init_data()

    try:
        telegram_user = validate_telegram_init_data(
            init_data,
            settings.telegram_bot_token.get_secret_value(),
        )
    except ValueError as exc:
        raise unauthorized_init_data() from exc

    user = await session.scalar(
        select(User).where(User.telegram_id == telegram_user["id"])
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Send /start to the MoneyMind bot before opening the Mini App.",
        )
    return user
