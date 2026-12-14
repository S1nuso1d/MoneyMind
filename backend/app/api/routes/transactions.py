from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.models import Account, Transaction, User
from app.schemas.transaction import TransactionCreate, TransactionRead, TransactionUpdate

router = APIRouter(prefix="/transactions", tags=["transactions"])

CurrentUser = Annotated[User, Depends(get_current_telegram_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


@router.get(
    "",
    response_model=list[TransactionRead],
    summary="List the current user's transactions",
)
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
    summary="Create a transaction in one of the current user's accounts",
)
async def create_transaction(
    payload: TransactionCreate,
    user: CurrentUser,
    session: DatabaseSession,
) -> Transaction:
    """Create a transaction only when its target account belongs to the user."""
    account = await session.scalar(
        select(Account).where(
            Account.id == payload.account_id,
            Account.user_id == user.id,
        )
    )
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found.",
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


async def get_owned_transaction(
    transaction_id: UUID,
    user: User,
    session: AsyncSession,
) -> Transaction:
    """Find a transaction only through an account owned by the current user."""
    statement = (
        select(Transaction)
        .join(Account, Transaction.account_id == Account.id)
        .where(
            Transaction.id == transaction_id,
            Account.user_id == user.id,
        )
    )
    transaction = await session.scalar(statement)
    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found.",
        )
    return transaction


@router.patch(
    "/{transaction_id}",
    response_model=TransactionRead,
    summary="Update one of the current user's transactions",
)
async def update_transaction(
    transaction_id: UUID,
    payload: TransactionUpdate,
    user: CurrentUser,
    session: DatabaseSession,
) -> Transaction:
    """Update only supplied fields after checking transaction ownership."""
    transaction = await get_owned_transaction(transaction_id, user, session)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(transaction, field, value)

    await session.commit()
    await session.refresh(transaction)
    return transaction


@router.delete(
    "/{transaction_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete one of the current user's transactions",
)
async def delete_transaction(
    transaction_id: UUID,
    user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    """Delete a transaction only after verifying ownership through its account."""
    transaction = await get_owned_transaction(transaction_id, user, session)
    await session.delete(transaction)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
