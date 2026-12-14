from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.models import Account, User
from app.schemas.account import AccountRead

router = APIRouter(prefix="/accounts", tags=["accounts"])

CurrentUser = Annotated[User, Depends(get_current_telegram_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


@router.get(
    "",
    response_model=list[AccountRead],
    summary="List the current user's accounts",
)
async def list_accounts(
    user: CurrentUser,
    session: DatabaseSession,
) -> list[AccountRead]:
    """Return only accounts owned by the authenticated Telegram user."""
    statement = (
        select(Account)
        .where(Account.user_id == user.id)
        .order_by(Account.created_at, Account.id)
    )
    accounts = (await session.scalars(statement)).all()
    return [
        AccountRead(
            account_id=account.id,
            name=account.name,
            currency=account.currency,
            opening_balance=account.opening_balance,
        )
        for account in accounts
    ]
