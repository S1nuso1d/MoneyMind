from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AccountDashboardSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    account_id: UUID
    account_name: str
    currency: str
    opening_balance: Decimal
    current_balance: Decimal
    income_this_month: Decimal
    expenses_this_month: Decimal
    transactions_count: int


class DashboardSummary(BaseModel):
    accounts: list[AccountDashboardSummary]


class CategorySpending(BaseModel):
    account_id: UUID
    category: str
    currency: str
    amount: Decimal
