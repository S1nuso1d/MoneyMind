from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.models import Account, User
from app.schemas.account import AccountCreate, AccountRead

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


@router.post(
    "",
    response_model=AccountRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account for the current user",
)
async def create_account(
    payload: AccountCreate,
    user: CurrentUser,
    session: DatabaseSession,
) -> AccountRead:
    """Create an account owned by the authenticated Telegram user."""
    existing = await session.scalar(
        select(Account.id).where(
            Account.user_id == user.id,
            Account.name == payload.name,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this name already exists.",
        )

    first_account = await session.scalar(
        select(Account.id).where(Account.user_id == user.id).limit(1)
    )
    if first_account is None:
        user.display_currency = payload.currency

    account = Account(
        id=uuid4(),
        user_id=user.id,
        name=payload.name,
        currency=payload.currency,
        opening_balance=payload.opening_balance,
    )
    session.add(account)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this name already exists.",
        ) from exc
    await session.refresh(account)
    return AccountRead(
        account_id=account.id,
        name=account.name,
        currency=account.currency,
        opening_balance=account.opening_balance,
    )
