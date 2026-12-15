from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.models import Account, Transaction, User
from app.schemas.dashboard import AccountDashboardSummary, CategorySpending, DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

CurrentUser = Annotated[User, Depends(get_current_telegram_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


@router.get(
    "/summary",
    response_model=DashboardSummary,
    summary="Get the current user's financial dashboard summary",
)
async def get_dashboard_summary(
    user: CurrentUser,
    session: DatabaseSession,
) -> DashboardSummary:
    """Return per-account balances and current-month totals for the authenticated user."""
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    income_total = func.coalesce(
        func.sum(case((Transaction.kind == "income", Transaction.amount), else_=0)),
        0,
    )
    expense_total = func.coalesce(
        func.sum(case((Transaction.kind == "expense", Transaction.amount), else_=0)),
        0,
    )
    income_this_month = func.coalesce(
        func.sum(
            case(
                (
                    (Transaction.kind == "income")
                    & (Transaction.occurred_at >= month_start),
                    Transaction.amount,
                ),
                else_=0,
            )
        ),
        0,
    )
    expenses_this_month = func.coalesce(
        func.sum(
            case(
                (
                    (Transaction.kind == "expense")
                    & (Transaction.occurred_at >= month_start),
                    Transaction.amount,
                ),
                else_=0,
            )
        ),
        0,
    )

    statement = (
        select(
            Account.id,
            Account.name,
            Account.currency,
            Account.opening_balance,
            income_total,
            expense_total,
            income_this_month,
            expenses_this_month,
            func.count(Transaction.id),
        )
        .outerjoin(Transaction, Transaction.account_id == Account.id)
        .where(Account.user_id == user.id)
        .group_by(Account.id)
        .order_by(Account.created_at, Account.id)
    )
    rows = (await session.execute(statement)).all()

    accounts = [
        AccountDashboardSummary(
            account_id=row[0],
            account_name=row[1],
            currency=row[2],
            opening_balance=row[3],
            current_balance=row[3] + row[4] - row[5],
            income_this_month=row[6],
            expenses_this_month=row[7],
            transactions_count=row[8],
        )
        for row in rows
    ]
    return DashboardSummary(accounts=accounts)


@router.get(
    "/spending-by-category",
    response_model=list[CategorySpending],
    summary="Get current-month expenses grouped by category",
)
async def get_spending_by_category(
    user: CurrentUser,
    session: DatabaseSession,
    account_id: UUID | None = None,
) -> list[CategorySpending]:
    """Return real expense totals, keeping account currencies separate."""
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    category_label = func.coalesce(Transaction.category, "Без категории")
    statement = (
        select(
            Transaction.account_id,
            category_label,
            Account.currency,
            func.sum(Transaction.amount),
        )
        .join(Account, Transaction.account_id == Account.id)
        .where(
            Account.user_id == user.id,
            Transaction.kind == "expense",
            Transaction.occurred_at >= month_start,
        )
    )
    if account_id is not None:
        statement = statement.where(Account.id == account_id)

    statement = statement.group_by(
        Transaction.account_id,
        category_label,
        Account.currency,
    ).order_by(func.sum(Transaction.amount).desc(), category_label)
    rows = (await session.execute(statement)).all()
    return [
        CategorySpending(
            account_id=row[0],
            category=row[1],
            currency=row[2],
            amount=row[3],
        )
        for row in rows
    ]
