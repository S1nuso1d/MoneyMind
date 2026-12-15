from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_telegram_user
from app.core.currency_codes import validate_currency_amount
from app.db.session import get_db_session
from app.models import (
    Account,
    Budget,
    FinancialGoal,
    GoalContribution,
    Liability,
    NotificationPreference,
    RecurringPayment,
    Transaction,
    User,
)
from app.schemas.planning import (
    BudgetCreate,
    BudgetRead,
    BudgetUpdate,
    ContributionCreate,
    GoalContributionRead,
    GoalCreate,
    GoalRead,
    LiabilityCreate,
    LiabilityUpdate,
    NotificationPreferenceUpdate,
)

router = APIRouter(prefix="/planning", tags=["financial planning"])
CurrentUser = Annotated[User, Depends(get_current_telegram_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]
ZERO = Decimal("0")


def add_months(anchor: date, months: int) -> date:
    month_index = anchor.year * 12 + anchor.month - 1 + months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    return date(year, month, min(anchor.day, monthrange(year, month)[1]))


def add_years(anchor: date, years: int) -> date:
    year = anchor.year + years
    return date(year, anchor.month, min(anchor.day, monthrange(year, anchor.month)[1]))


def period_end(start: date, period: str) -> date:
    if period == "weekly":
        return start + timedelta(days=6)
    if period == "yearly":
        return add_years(start, 1) - timedelta(days=1)
    return add_months(start, 1) - timedelta(days=1)


def first_due_on_or_after(
    due: date,
    today: date,
    frequency: str,
    interval: int,
    *,
    anchor_day: int | None = None,
    anchor_month: int | None = None,
) -> date:
    """Skip elapsed recurring occurrences without truncating long-running schedules."""
    if due >= today:
        return due
    if frequency == "weekly":
        step_days = 7 * interval
        periods = ((today - due).days + step_days - 1) // step_days
        return due + timedelta(days=periods * step_days)

    from app.api.routes.recurring_payments import advance_due_date

    while due < today:
        due = advance_due_date(
            due, frequency, interval,
            anchor_day=anchor_day, anchor_month=anchor_month,
        )
    return due


def local_day_start_utc(day: date, timezone_name: str) -> datetime:
    """Convert a user's local midnight to an aware UTC timestamp."""
    return datetime.combine(
        day, datetime.min.time(), tzinfo=ZoneInfo(timezone_name)
    ).astimezone(UTC)


async def get_user_timezone(user: User, session: AsyncSession) -> str:
    """Use the timezone saved with notification preferences for date-based finance."""
    preferences = await session.get(NotificationPreference, user.id)
    return preferences.timezone if preferences is not None else "UTC"


def period_bounds(anchor: date, period: str, on_date: date) -> tuple[date, date]:
    if on_date < anchor:
        return anchor, period_end(anchor, period)
    if period == "weekly":
        cycles = (on_date - anchor).days // 7
        start = anchor + timedelta(days=cycles * 7)
        return start, start + timedelta(days=6)
    if period == "yearly":
        cycles = on_date.year - anchor.year
        start = add_years(anchor, cycles)
        if start > on_date:
            cycles -= 1
        start = add_years(anchor, cycles)
        return start, add_years(anchor, cycles + 1) - timedelta(days=1)
    cycles = (on_date.year - anchor.year) * 12 + on_date.month - anchor.month
    start = add_months(anchor, cycles)
    if start > on_date:
        cycles -= 1
    return add_months(anchor, cycles), add_months(anchor, cycles + 1) - timedelta(days=1)


async def budget_read(
    item: Budget,
    user: User,
    session: AsyncSession,
    *,
    as_of: date | None = None,
    timezone_name: str = "UTC",
) -> BudgetRead:
    local_today = datetime.now(ZoneInfo(timezone_name)).date()
    period_start, end = period_bounds(item.starts_on, item.period, as_of or local_today)
    period_start_at = local_day_start_utc(period_start, timezone_name)
    period_end_at = local_day_start_utc(end + timedelta(days=1), timezone_name)
    query = select(func.coalesce(func.sum(Transaction.amount), 0)).join(Account, Account.id == Transaction.account_id).where(
        Account.user_id == user.id, Transaction.kind == "expense", Transaction.category == item.category,
        Account.currency == item.currency, Transaction.occurred_at >= period_start_at,
        Transaction.occurred_at < period_end_at,
    )
    if item.account_id is not None:
        query = query.where(Account.id == item.account_id)
    spent = Decimal(await session.scalar(query) or ZERO)
    remaining = max(item.amount - spent, ZERO)
    usage = (spent / item.amount * Decimal("100")).quantize(Decimal("0.01"))
    return BudgetRead(
        id=item.id, account_id=item.account_id, category=item.category, amount=item.amount,
        currency=item.currency,
        period=item.period,
        starts_on=item.starts_on,
        current_period_start=period_start,
        current_period_end=end,
        is_active=item.is_active,
        spent=spent, remaining=remaining, usage_percent=usage,
    )


@router.get("/budgets", response_model=list[BudgetRead])
async def list_budgets(user: CurrentUser, session: DatabaseSession):
    items = (await session.scalars(select(Budget).where(Budget.user_id == user.id).order_by(Budget.starts_on.desc()))).all()
    timezone_name = await get_user_timezone(user, session)
    return [
        await budget_read(item, user, session, timezone_name=timezone_name)
        for item in items
    ]


@router.post("/budgets", response_model=BudgetRead, status_code=status.HTTP_201_CREATED)
async def create_budget(payload: BudgetCreate, user: CurrentUser, session: DatabaseSession):
    if payload.account_id is not None:
        account = await session.scalar(select(Account).where(Account.id == payload.account_id, Account.user_id == user.id))
        if account is None:
            raise HTTPException(404, "Account not found.")
        if account.currency != payload.currency:
            raise HTTPException(422, "Budget currency must match the selected account currency.")
    item = Budget(user_id=user.id, **payload.model_dump())
    session.add(item)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            409, "A budget already exists for this category, account and period."
        ) from exc
    await session.refresh(item)
    timezone_name = await get_user_timezone(user, session)
    return await budget_read(item, user, session, timezone_name=timezone_name)


@router.patch("/budgets/{budget_id}", response_model=BudgetRead)
async def update_budget(budget_id: UUID, payload: BudgetUpdate, user: CurrentUser, session: DatabaseSession):
    item = await session.scalar(select(Budget).where(Budget.id == budget_id, Budget.user_id == user.id))
    if item is None:
        raise HTTPException(404, "Budget not found.")
    changes = payload.model_dump(exclude_unset=True)
    account_id = changes.get("account_id", item.account_id)
    currency = changes.get("currency", item.currency)
    if account_id is not None:
        account = await session.scalar(select(Account).where(Account.id == account_id, Account.user_id == user.id))
        if account is None:
            raise HTTPException(404, "Account not found.")
        if account.currency != currency:
            raise HTTPException(422, "Budget currency must match the selected account currency.")
    try:
        validate_currency_amount(changes.get("amount", item.amount), currency)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    for key, value in changes.items():
        setattr(item, key, value)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            409, "A budget already exists for this category, account and period."
        ) from exc
    await session.refresh(item)
    timezone_name = await get_user_timezone(user, session)
    return await budget_read(item, user, session, timezone_name=timezone_name)


@router.delete("/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_budget(budget_id: UUID, user: CurrentUser, session: DatabaseSession):
    item = await session.scalar(select(Budget).where(Budget.id == budget_id, Budget.user_id == user.id))
    if item is None:
        raise HTTPException(404, "Budget not found.")
    await session.delete(item)
    await session.commit()


def monthly_required_contribution(
    target_amount: Decimal,
    current_amount: Decimal,
    due_date: date | None,
    today: date,
) -> Decimal | None:
    """Calculate the required monthly contribution using the user's local date."""
    remaining = max(target_amount - current_amount, ZERO)
    if due_date is None or due_date <= today or remaining == ZERO:
        return None
    months = max(
        1,
        (due_date.year - today.year) * 12
        + due_date.month
        - today.month
        + int(due_date.day > today.day),
    )
    return (remaining / months).quantize(Decimal("0.01"))


async def goal_read(
    goal: FinancialGoal,
    session: AsyncSession,
    *,
    timezone_name: str = "UTC",
) -> GoalRead:
    current = Decimal(await session.scalar(select(func.coalesce(func.sum(GoalContribution.amount), 0)).where(GoalContribution.goal_id == goal.id)) or ZERO)
    local_today = datetime.now(ZoneInfo(timezone_name)).date()
    monthly = monthly_required_contribution(
        goal.target_amount, current, goal.due_date, local_today
    )
    return GoalRead(id=goal.id, name=goal.name, target_amount=goal.target_amount, current_amount=current,
                    currency=goal.currency, due_date=goal.due_date, is_completed=goal.is_completed or current >= goal.target_amount,
                    monthly_required=monthly)


@router.get("/goals", response_model=list[GoalRead])
async def list_goals(user: CurrentUser, session: DatabaseSession):
    goals = (await session.scalars(select(FinancialGoal).where(FinancialGoal.user_id == user.id).order_by(FinancialGoal.created_at.desc()))).all()
    timezone_name = await get_user_timezone(user, session)
    return [
        await goal_read(goal, session, timezone_name=timezone_name)
        for goal in goals
    ]


@router.post("/goals", response_model=GoalRead, status_code=status.HTTP_201_CREATED)
async def create_goal(payload: GoalCreate, user: CurrentUser, session: DatabaseSession):
    goal = FinancialGoal(user_id=user.id, **payload.model_dump())
    session.add(goal)
    await session.commit()
    await session.refresh(goal)
    timezone_name = await get_user_timezone(user, session)
    return await goal_read(goal, session, timezone_name=timezone_name)


@router.get("/goals/{goal_id}/contributions", response_model=list[GoalContributionRead])
async def list_goal_contributions(
    goal_id: UUID, user: CurrentUser, session: DatabaseSession
):
    goal = await session.scalar(
        select(FinancialGoal).where(
            FinancialGoal.id == goal_id, FinancialGoal.user_id == user.id
        )
    )
    if goal is None:
        raise HTTPException(404, "Goal not found.")
    contributions = (
        await session.scalars(
            select(GoalContribution)
            .where(
                GoalContribution.goal_id == goal.id,
                GoalContribution.user_id == user.id,
            )
            .order_by(GoalContribution.contributed_on.desc(), GoalContribution.created_at.desc())
        )
    ).all()
    return contributions


@router.post("/goals/{goal_id}/contributions", response_model=GoalRead, status_code=status.HTTP_201_CREATED)
async def contribute_to_goal(goal_id: UUID, payload: ContributionCreate, user: CurrentUser, session: DatabaseSession):
    goal = await session.scalar(
        select(FinancialGoal)
        .where(FinancialGoal.id == goal_id, FinancialGoal.user_id == user.id)
        .with_for_update()
    )
    if goal is None:
        raise HTTPException(404, "Goal not found.")
    current = Decimal(
        await session.scalar(
            select(func.coalesce(func.sum(GoalContribution.amount), 0)).where(
                GoalContribution.goal_id == goal.id
            )
        )
        or ZERO
    )
    try:
        validate_currency_amount(payload.amount, goal.currency)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if current + payload.amount > goal.target_amount:
        raise HTTPException(422, "Contribution exceeds the remaining goal amount.")
    session.add(GoalContribution(goal_id=goal.id, user_id=user.id, **payload.model_dump()))
    await session.flush()
    if current + payload.amount == goal.target_amount:
        goal.is_completed = True
    await session.commit()
    await session.refresh(goal)
    timezone_name = await get_user_timezone(user, session)
    return await goal_read(goal, session, timezone_name=timezone_name)


@router.delete("/goals/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal(goal_id: UUID, user: CurrentUser, session: DatabaseSession):
    goal = await session.scalar(select(FinancialGoal).where(FinancialGoal.id == goal_id, FinancialGoal.user_id == user.id))
    if goal is None:
        raise HTTPException(404, "Goal not found.")
    await session.delete(goal)
    await session.commit()


@router.get("/net-worth")
async def net_worth(user: CurrentUser, session: DatabaseSession):
    accounts = (await session.execute(select(Account).where(Account.user_id == user.id))).scalars().all()
    assets: dict[str, Decimal] = {}
    for account in accounts:
        delta = await session.scalar(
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
        assets[account.currency] = assets.get(account.currency, ZERO) + account.opening_balance + Decimal(delta or ZERO)
    debts = (await session.execute(select(Liability.currency, func.sum(Liability.amount)).where(
        Liability.user_id == user.id, Liability.is_active.is_(True)
    ).group_by(Liability.currency))).all()
    liabilities = {currency: Decimal(amount or ZERO) for currency, amount in debts}
    currencies = sorted(set(assets) | set(liabilities))
    return {"by_currency": [{"currency": currency, "assets": assets.get(currency, ZERO),
                              "liabilities": liabilities.get(currency, ZERO),
                              "net_worth": assets.get(currency, ZERO) - liabilities.get(currency, ZERO)}
                             for currency in currencies],
            "note": "Currencies are intentionally kept separate; convert using the user's display-currency rates."}


@router.get("/liabilities")
async def list_liabilities(user: CurrentUser, session: DatabaseSession):
    rows = (await session.scalars(select(Liability).where(Liability.user_id == user.id).order_by(Liability.due_date))).all()
    return [{"id": row.id, "name": row.name, "amount": row.amount, "currency": row.currency,
             "due_date": row.due_date, "is_active": row.is_active} for row in rows]


@router.post("/liabilities", status_code=status.HTTP_201_CREATED)
async def create_liability(payload: LiabilityCreate, user: CurrentUser, session: DatabaseSession):
    row = Liability(user_id=user.id, **payload.model_dump())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return {"id": row.id, "name": row.name, "amount": row.amount, "currency": row.currency,
            "due_date": row.due_date, "is_active": row.is_active}


@router.patch("/liabilities/{liability_id}")
async def update_liability(
    liability_id: UUID,
    payload: LiabilityUpdate,
    user: CurrentUser,
    session: DatabaseSession,
):
    row = await session.scalar(
        select(Liability).where(
            Liability.id == liability_id, Liability.user_id == user.id
        )
    )
    if row is None:
        raise HTTPException(404, "Liability not found.")
    changes = payload.model_dump(exclude_unset=True)
    try:
        validate_currency_amount(
            changes.get("amount", row.amount),
            changes.get("currency", row.currency),
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    for key, value in changes.items():
        setattr(row, key, value)
    await session.commit()
    await session.refresh(row)
    return {
        "id": row.id,
        "name": row.name,
        "amount": row.amount,
        "currency": row.currency,
        "due_date": row.due_date,
        "is_active": row.is_active,
    }


@router.delete("/liabilities/{liability_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_liability(
    liability_id: UUID, user: CurrentUser, session: DatabaseSession
):
    row = await session.scalar(
        select(Liability).where(
            Liability.id == liability_id, Liability.user_id == user.id
        )
    )
    if row is None:
        raise HTTPException(404, "Liability not found.")
    await session.delete(row)
    await session.commit()


@router.get("/cash-flow")
async def cash_flow(
    user: CurrentUser,
    session: DatabaseSession,
    days: Annotated[int, Query(ge=7, le=366)] = 90,
):
    timezone_name = await get_user_timezone(user, session)
    today = datetime.now(ZoneInfo(timezone_name)).date()
    end = today + timedelta(days=days)
    payments = (
        await session.scalars(
            select(RecurringPayment).where(
                RecurringPayment.user_id == user.id,
                RecurringPayment.is_active.is_(True),
                RecurringPayment.next_due_date <= end,
            )
        )
    ).all()
    account_rows = (
        await session.scalars(select(Account).where(Account.user_id == user.id))
    ).all()
    accounts = {account.id: account for account in account_rows}
    current_balances: dict[UUID, Decimal] = {}
    for account in account_rows:
        delta = await session.scalar(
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
        current_balances[account.id] = account.opening_balance + Decimal(delta or ZERO)

    events: list[dict[str, object]] = []
    for payment in payments:
        from app.api.routes.recurring_payments import advance_due_date

        due = first_due_on_or_after(
            payment.next_due_date,
            today,
            payment.frequency,
            payment.interval,
            anchor_day=payment.anchor_day,
            anchor_month=payment.anchor_month,
        )
        while due <= end:
            account = accounts[payment.account_id]
            events.append(
                {
                    "date": due,
                    "kind": payment.kind,
                    "name": payment.name,
                    "amount": payment.amount,
                    "currency": account.currency,
                    "account_id": account.id,
                    "account_name": account.name,
                    "source": "recurring",
                }
            )
            due = advance_due_date(
                due, payment.frequency, payment.interval,
                anchor_day=payment.anchor_day, anchor_month=payment.anchor_month,
            )

    events.sort(key=lambda event: (event["date"], event["kind"] != "income"))
    projected_balances = dict(current_balances)
    for event in events:
        account_id = event["account_id"]
        amount = Decimal(str(event["amount"]))
        if event["kind"] == "income":
            projected_balances[account_id] += amount
        else:
            projected_balances[account_id] -= amount
        event["projected_balance_after"] = projected_balances[account_id]

    balances = [
        {
            "account_id": account.id,
            "account_name": account.name,
            "currency": account.currency,
            "current_balance": current_balances[account.id],
            "projected_balance": projected_balances[account.id],
        }
        for account in account_rows
    ]
    month_end_balances: list[dict[str, object]] = []
    month_cursor = today.replace(day=1)
    while True:
        month_end = date(
            month_cursor.year,
            month_cursor.month,
            monthrange(month_cursor.year, month_cursor.month)[1],
        )
        if month_end > end:
            break
        for account in account_rows:
            balance = current_balances[account.id]
            for event in events:
                if event["account_id"] != account.id or event["date"] > month_end:
                    continue
                amount = Decimal(str(event["amount"]))
                balance += amount if event["kind"] == "income" else -amount
            month_end_balances.append(
                {
                    "date": month_end,
                    "account_id": account.id,
                    "account_name": account.name,
                    "currency": account.currency,
                    "projected_balance": balance,
                }
            )
        month_cursor = add_months(month_cursor, 1)
    return {
        "from": today,
        "to": end,
        "events": events,
        "balances": balances,
        "month_end_balances": month_end_balances,
        "note": (
            "Projection starts from current account balances and applies scheduled "
            "recurring income and expenses. Unscheduled future income is not assumed."
        ),
    }


async def collect_spending_anomalies(
    user: User,
    session: AsyncSession,
    today: date,
    timezone_name: str = "UTC",
) -> list[dict[str, object]]:
    recent_start = today - timedelta(days=6)
    baseline_start = today - timedelta(days=34)
    recent_from = local_day_start_utc(recent_start, timezone_name)
    baseline_from = local_day_start_utc(baseline_start, timezone_name)
    recent_to = local_day_start_utc(today + timedelta(days=1), timezone_name)
    rows = (
        await session.execute(
            select(
                Transaction.category,
                Account.currency,
                func.sum(Transaction.amount)
                .filter(Transaction.occurred_at >= recent_from)
                .label("recent"),
                func.sum(Transaction.amount)
                .filter(
                    Transaction.occurred_at >= baseline_from,
                    Transaction.occurred_at < recent_from,
                )
                .label("baseline"),
                func.count(Transaction.id)
                .filter(Transaction.occurred_at >= recent_from)
                .label("recent_count"),
                func.count(Transaction.id)
                .filter(
                    Transaction.occurred_at >= baseline_from,
                    Transaction.occurred_at < recent_from,
                )
                .label("baseline_count"),
            )
            .join(Account, Account.id == Transaction.account_id)
            .where(
                Account.user_id == user.id,
                Transaction.kind == "expense",
                Transaction.occurred_at >= baseline_from,
                Transaction.occurred_at < recent_to,
            )
            .group_by(Transaction.category, Account.currency)
        )
    ).all()
    alerts: list[dict[str, object]] = []
    for category, currency, recent, baseline, recent_count, baseline_count in rows:
        recent_value = Decimal(recent or ZERO)
        baseline_week = Decimal(baseline or ZERO) / Decimal(4)
        if (
            baseline_count >= 3
            and recent_count >= 2
            and baseline_week > ZERO
            and recent_value >= baseline_week * Decimal("1.4")
            and recent_value - baseline_week >= max(
                Decimal("1"), baseline_week * Decimal("0.4")
            )
        ):
            alerts.append(
                {
                    "category": category or "Без категории",
                    "currency": currency,
                    "recent_7_days": recent_value,
                    "baseline_weekly": baseline_week,
                    "increase_percent": (
                        (recent_value / baseline_week - 1) * 100
                    ).quantize(Decimal("0.1")),
                }
            )
    return alerts


@router.get("/anomalies")
async def spending_anomalies(user: CurrentUser, session: DatabaseSession):
    timezone_name = await get_user_timezone(user, session)
    today = datetime.now(ZoneInfo(timezone_name)).date()
    alerts = await collect_spending_anomalies(
        user, session, today, timezone_name=timezone_name
    )
    return {
        "period_days": 7,
        "baseline_days": 28,
        "alerts": alerts,
        "note": (
            "Alerts require at least three baseline and two recent transactions. "
            "They are statistical signals, not fraud detection."
        ),
    }


@router.get("/notifications/preferences")
async def get_notification_preferences(user: CurrentUser, session: DatabaseSession):
    row = await session.get(NotificationPreference, user.id)
    if row is None:
        row = NotificationPreference(user_id=user.id)
        session.add(row)
        await session.commit()
        await session.refresh(row)
    return {key: getattr(row, key) for key in ("enabled", "payment_reminders", "budget_warnings", "anomaly_alerts", "days_before_payment", "timezone")}


@router.put("/notifications/preferences")
async def update_notification_preferences(payload: NotificationPreferenceUpdate, user: CurrentUser, session: DatabaseSession):
    try:
        ZoneInfo(payload.timezone)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(422, "Unknown IANA timezone.") from exc
    row = await session.get(NotificationPreference, user.id)
    if row is None:
        row = NotificationPreference(user_id=user.id)
        session.add(row)
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    await session.commit()
    await session.refresh(row)
    return {key: getattr(row, key) for key in NotificationPreferenceUpdate.model_fields}
