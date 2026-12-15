from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies import get_current_telegram_user
from app.core.currency_codes import validate_currency_amount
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
    account_id: UUID | None = None,
    kind: Literal["income", "expense"] | None = None,
    category: Annotated[str | None, Query(min_length=1, max_length=80)] = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> list[Transaction]:
    """Return only the user's transactions, optionally narrowed by filters."""
    for date_value in (date_from, date_to):
        if date_value is not None and date_value.utcoffset() is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Date filters must include timezone information.",
            )
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="date_from must be earlier than or equal to date_to.",
        )

    statement = (
        select(Transaction)
        .options(selectinload(Transaction.account))
        .join(Account, Transaction.account_id == Account.id)
        .where(Account.user_id == user.id)
    )
    if account_id is not None:
        statement = statement.where(Transaction.account_id == account_id)
    if kind is not None:
        statement = statement.where(Transaction.kind == kind)
    if category is not None:
        statement = statement.where(Transaction.category == category)
    if date_from is not None:
        statement = statement.where(Transaction.occurred_at >= date_from)
    if date_to is not None:
        statement = statement.where(Transaction.occurred_at <= date_to)

    statement = (
        statement.order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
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

    try:
        validate_currency_amount(payload.amount, account.currency)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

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
    changes = payload.model_dump(exclude_unset=True)
    if "amount" in changes:
        try:
            validate_currency_amount(changes["amount"], transaction.account.currency)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
    for field, value in changes.items():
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
