from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.currency_codes import CurrencyCode, validate_currency_amount

PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=19, decimal_places=4)]


class BudgetCreate(BaseModel):
    account_id: UUID | None = None
    category: str = Field(min_length=1, max_length=80)
    amount: PositiveAmount
    currency: CurrencyCode
    period: str = Field(default="monthly", pattern=r"^(weekly|monthly|yearly)$")
    starts_on: date

    @model_validator(mode="after")
    def validate_amount_precision(self) -> "BudgetCreate":
        validate_currency_amount(self.amount, self.currency)
        return self


class BudgetUpdate(BaseModel):
    account_id: UUID | None = None
    category: str | None = Field(default=None, min_length=1, max_length=80)
    amount: PositiveAmount | None = None
    currency: CurrencyCode | None = None
    period: str | None = Field(default=None, pattern=r"^(weekly|monthly|yearly)$")
    starts_on: date | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_changes(self) -> "BudgetUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        for field in ("category", "amount", "currency", "period", "starts_on", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class BudgetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    account_id: UUID | None
    category: str
    amount: Decimal
    currency: str
    period: str
    starts_on: date
    current_period_start: date
    current_period_end: date
    is_active: bool
    spent: Decimal = Decimal("0")
    remaining: Decimal = Decimal("0")
    usage_percent: Decimal = Decimal("0")


class GoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    target_amount: PositiveAmount
    currency: CurrencyCode
    due_date: date | None = None

    @model_validator(mode="after")
    def validate_target_precision(self) -> "GoalCreate":
        validate_currency_amount(self.target_amount, self.currency)
        return self


class GoalRead(BaseModel):
    id: UUID
    name: str
    target_amount: Decimal
    current_amount: Decimal
    currency: str
    due_date: date | None
    is_completed: bool
    monthly_required: Decimal | None


class ContributionCreate(BaseModel):
    amount: PositiveAmount
    contributed_on: date
    note: str | None = Field(default=None, max_length=250)


class LiabilityCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    amount: Annotated[Decimal, Field(ge=0, max_digits=19, decimal_places=4)]
    currency: CurrencyCode
    due_date: date | None = None

    @model_validator(mode="after")
    def validate_amount_precision(self) -> "LiabilityCreate":
        validate_currency_amount(self.amount, self.currency)
        return self


class NotificationPreferenceUpdate(BaseModel):
    enabled: bool = True
    payment_reminders: bool = True
    budget_warnings: bool = True
    anomaly_alerts: bool = True
    days_before_payment: int = Field(default=1, ge=0, le=30)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)


class GoalContributionRead(BaseModel):
    id: UUID
    amount: Decimal
    contributed_on: date
    note: str | None


class LiabilityUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    amount: Annotated[Decimal, Field(ge=0, max_digits=19, decimal_places=4)] | None = None
    currency: CurrencyCode | None = None
    due_date: date | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_changes(self) -> "LiabilityUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        for field in ("name", "amount", "currency", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self
