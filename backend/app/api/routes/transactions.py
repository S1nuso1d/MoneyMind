from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.models import Account, Transaction, User
from app.schemas.transaction import TransactionCreate, TransactionRead

router = APIRouter(prefix="/transactions", tags=["transactions"])

CurrentUser = Annotated[User, Depends(get_current_telegram_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


@router.get("", response_model=list[TransactionRead], summary="List the current user's transactions")
async def list_transactions(
    user: CurrentUser,
    session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Transaction]:
    """Return transactions belonging only to the authenticated Telegram user."""
    statement = (
        select(Transaction)
        .join(Account, Transaction.account_id == Account.id)
        .where(Account.user_id == user.id)
        .order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await session.scalars(statement)
    return list(result.all())


@router.post(
    "",
    response_model=TransactionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a transaction for the current user's account",
)
async def create_transaction(
    payload: TransactionCreate,
    user: CurrentUser,
    session: DatabaseSession,
) -> Transaction:
    """Create a transaction without accepting a client-supplied account or user ID."""
    account = await session.scalar(
        select(Account)
        .where(Account.user_id == user.id)
        .order_by(Account.created_at, Account.id)
        .limit(1)
    )
    if account is None:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Create an account with the MoneyMind bot before adding transactions.",
        )

    transaction = Transaction(
        account_id=account.id,
        kind=payload.kind,
        amount=payload.amount,
        category=payload.category,
        description=payload.description,
    )
    if payload.occurred_at is not None:
        transaction.occurred_at = payload.occurred_at

    session.add(transaction)
    await session.commit()
    await session.refresh(transaction)
    return transaction
