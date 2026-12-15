from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Frequency = Literal["weekly", "monthly", "yearly"]
TransactionKind = Literal["income", "expense"]


class RecurringPaymentCreate(BaseModel):
    account_id: UUID
    name: str = Field(min_length=1, max_length=120)
    amount: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    category: str | None = Field(default=None, max_length=80)
    kind: TransactionKind = "expense"
    frequency: Frequency
    interval: int = Field(default=1, ge=1, le=120)
    next_due_date: date
    timezone: str = Field(default="UTC", min_length=1, max_length=64)

    model_config = ConfigDict(str_strip_whitespace=True)


class RecurringPaymentUpdate(BaseModel):
    account_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=120)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=19, decimal_places=4)
    category: str | None = Field(default=None, max_length=80)
    kind: TransactionKind | None = None
    frequency: Frequency | None = None
    interval: int | None = Field(default=None, ge=1, le=120)
    next_due_date: date | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_changes(self) -> "RecurringPaymentUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        required_fields = (
            "account_id", "name", "amount", "kind", "frequency", "interval",
            "next_due_date", "timezone", "is_active",
        )
        for field in required_fields:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class RecurringPaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    account_name: str
    currency: str
    name: str
    amount: Decimal
    category: str | None
    kind: TransactionKind
    frequency: Frequency
    interval: int
    next_due_date: date
    timezone: str
    is_active: bool


class ForecastItem(BaseModel):
    recurring_payment_id: UUID
    name: str
    kind: TransactionKind
    amount: Decimal
    currency: str
    due_date: date
    overdue: bool


class ForecastTotal(BaseModel):
    currency: str
    amount: Decimal


class RecurringForecastRead(BaseModel):
    days: int
    items: list[ForecastItem]
    totals: list[ForecastTotal]
