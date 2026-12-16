import calendar
from datetime import date, datetime, time, timedelta
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_telegram_user
from app.core.currency_codes import validate_currency_amount
from app.db.session import get_db_session
from app.models import Account, RecurringPayment, Transaction, User
from app.schemas.recurring_payment import (
    ForecastItem,
    ForecastTotal,
    RecurringForecastRead,
    RecurringPaymentCreate,
    RecurringPaymentRead,
    RecurringPaymentUpdate,
)

router = APIRouter(prefix="/recurring-payments", tags=["recurring payments"])
CurrentUser = Annotated[User, Depends(get_current_telegram_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


def advance_due_date(
    value: date,
    frequency: str,
    interval: int,
    *,
    anchor_day: int | None = None,
    anchor_month: int | None = None,
) -> date:
    """Advance a schedule without losing its original day/month at short months."""
    if frequency == "weekly":
        return value + timedelta(weeks=interval)
    day = anchor_day or value.day
    if frequency == "monthly":
        month_index = value.year * 12 + value.month - 1 + interval
        year, month_zero = divmod(month_index, 12)
        month = month_zero + 1
        return date(year, month, min(day, calendar.monthrange(year, month)[1]))
    year = value.year + interval
    month = anchor_month or value.month
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


async def owned_account(account_id: UUID, user: User, session: AsyncSession) -> Account:
    account = await session.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    return account


def serialize(payment: RecurringPayment, account: Account) -> RecurringPaymentRead:
    return RecurringPaymentRead(
        id=payment.id, account_id=payment.account_id, account_name=account.name,
        currency=account.currency, name=payment.name, amount=payment.amount,
        category=payment.category,
        kind=payment.kind,
        frequency=payment.frequency,
        interval=payment.interval,
        next_due_date=payment.next_due_date, timezone=payment.timezone,
        is_active=payment.is_active,
    )


@router.get("", response_model=list[RecurringPaymentRead])
async def list_recurring_payments(user: CurrentUser, session: DatabaseSession):
    rows = (await session.execute(
        select(RecurringPayment, Account)
        .join(Account, RecurringPayment.account_id == Account.id)
        .where(RecurringPayment.user_id == user.id)
        .order_by(RecurringPayment.is_active.desc(), RecurringPayment.next_due_date)
    )).all()
    return [serialize(payment, account) for payment, account in rows]


@router.post("", response_model=RecurringPaymentRead, status_code=status.HTTP_201_CREATED)
async def create_recurring_payment(
    payload: RecurringPaymentCreate, user: CurrentUser, session: DatabaseSession
):
    account = await owned_account(payload.account_id, user, session)
    try:
        validate_currency_amount(payload.amount, account.currency)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        ZoneInfo(payload.timezone)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(status_code=422, detail="Unknown timezone.") from exc
    payment = RecurringPayment(
        user_id=user.id, account_id=account.id, name=payload.name, amount=payload.amount,
        category=payload.category,
        kind=payload.kind,
        frequency=payload.frequency,
        interval=payload.interval,
        next_due_date=payload.next_due_date,
        anchor_day=payload.next_due_date.day,
        anchor_month=payload.next_due_date.month,
        timezone=payload.timezone,
    )
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    return serialize(payment, account)


async def owned_payment(payment_id: UUID, user: User, session: AsyncSession):
    row = await session.execute(
        select(RecurringPayment, Account)
        .join(Account, RecurringPayment.account_id == Account.id)
        .where(RecurringPayment.id == payment_id, RecurringPayment.user_id == user.id)
    )
    result = row.first()
    if result is None:
        raise HTTPException(status_code=404, detail="Recurring payment not found.")
    return result


@router.patch("/{payment_id}", response_model=RecurringPaymentRead)
async def update_recurring_payment(
    payment_id: UUID, payload: RecurringPaymentUpdate, user: CurrentUser, session: DatabaseSession
):
    payment, account = await owned_payment(payment_id, user, session)
    changes = payload.model_dump(exclude_unset=True)
    if "account_id" in changes:
        if "amount" not in changes:
            raise HTTPException(
                status_code=422,
                detail="Provide amount in the new account currency when changing accounts.",
            )
        account = await owned_account(changes["account_id"], user, session)
    if "amount" in changes or "account_id" in changes:
        try:
            validate_currency_amount(changes.get("amount", payment.amount), account.currency)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if "timezone" in changes:
        try:
            ZoneInfo(changes["timezone"])
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(status_code=422, detail="Unknown timezone.") from exc
    if "next_due_date" in changes:
        payment.anchor_day = changes["next_due_date"].day
        payment.anchor_month = changes["next_due_date"].month
    for field, value in changes.items():
        setattr(payment, field, value)
    await session.commit()
    await session.refresh(payment)
    return serialize(payment, account)


@router.delete("/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recurring_payment(
    payment_id: UUID, user: CurrentUser, session: DatabaseSession
) -> Response:
    payment, _ = await owned_payment(payment_id, user, session)
    await session.delete(payment)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/forecast", response_model=RecurringForecastRead)
async def recurring_forecast(
    user: CurrentUser,
    session: DatabaseSession,
    days: Annotated[int, Query(ge=1, le=366)] = 30,
) -> RecurringForecastRead:
    rows = (await session.execute(
        select(RecurringPayment, Account)
        .join(Account, RecurringPayment.account_id == Account.id)
        .where(RecurringPayment.user_id == user.id, RecurringPayment.is_active.is_(True))
        .order_by(RecurringPayment.next_due_date)
    )).all()
    items: list[ForecastItem] = []
    totals: dict[str, object] = {}
    for payment, account in rows:
        try:
            local_today = datetime.now(ZoneInfo(payment.timezone)).date()
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(status_code=422, detail="Unknown timezone.") from exc
        horizon = local_today + timedelta(days=days)
        due = payment.next_due_date
        if due < local_today:
            # The stored date is the single next unpaid occurrence. Do not
            # invent a backlog of missed occurrences that were never recorded.
            items.append(ForecastItem(
                recurring_payment_id=payment.id, name=payment.name, kind=payment.kind,
                amount=payment.amount, currency=account.currency, due_date=due,
                overdue=True,
            ))
            if payment.kind == "expense":
                totals[account.currency] = totals.get(account.currency, 0) + payment.amount
            due = advance_due_date(
                due, payment.frequency, payment.interval,
                anchor_day=payment.anchor_day, anchor_month=payment.anchor_month,
            )
            while due < local_today:
                due = advance_due_date(
                    due, payment.frequency, payment.interval,
                    anchor_day=payment.anchor_day, anchor_month=payment.anchor_month,
                )

        while due <= horizon:
            items.append(ForecastItem(
                recurring_payment_id=payment.id, name=payment.name, kind=payment.kind,
                amount=payment.amount, currency=account.currency, due_date=due,
                overdue=False,
            ))
            if payment.kind == "expense":
                totals[account.currency] = totals.get(account.currency, 0) + payment.amount
            due = advance_due_date(
                due, payment.frequency, payment.interval,
                anchor_day=payment.anchor_day, anchor_month=payment.anchor_month,
            )
    return RecurringForecastRead(
        days=days, items=items,
        totals=[
            ForecastTotal(currency=currency, amount=amount)
            for currency, amount in sorted(totals.items())
        ],
    )


@router.post("/{payment_id}/pay", response_model=dict, status_code=status.HTTP_201_CREATED)
async def mark_recurring_payment_paid(
    payment_id: UUID, user: CurrentUser, session: DatabaseSession
):
    payment, account = await owned_payment(payment_id, user, session)
    if not payment.is_active:
        raise HTTPException(status_code=409, detail="Recurring payment is paused.")
    due_date = payment.next_due_date
    existing = await session.scalar(select(Transaction.id).where(
        Transaction.recurring_payment_id == payment.id,
        Transaction.recurring_due_date == due_date,
    ))
    if existing is not None:
        raise HTTPException(status_code=409, detail="This occurrence has already been recorded.")
    try:
        zone = ZoneInfo(payment.timezone)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(status_code=422, detail="Unknown timezone.") from exc
    transaction = Transaction(
        account_id=account.id, kind=payment.kind, amount=payment.amount,
        category=payment.category, description=payment.name,
        occurred_at=datetime.combine(due_date, time.min, tzinfo=zone),
        recurring_payment_id=payment.id, recurring_due_date=due_date,
    )
    payment.next_due_date = advance_due_date(
        due_date,
        payment.frequency,
        payment.interval,
        anchor_day=payment.anchor_day,
        anchor_month=payment.anchor_month,
    )
    session.add(transaction)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="This occurrence has already been recorded.",
        ) from exc
    await session.refresh(transaction)
    return {
        "transaction_id": str(transaction.id),
        "next_due_date": payment.next_due_date.isoformat(),
    }
