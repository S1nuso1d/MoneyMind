from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TransactionCreate(BaseModel):
    account_id: UUID
    kind: Literal["income", "expense"]
    amount: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    category_id: UUID | None = None
    category: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    occurred_at: datetime | None = None


class TransactionUpdate(BaseModel):
    kind: Literal["income", "expense"] | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=19, decimal_places=4)
    category_id: UUID | None = None
    category: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    occurred_at: datetime | None = None

    @model_validator(mode="after")
    def validate_changes(self) -> "TransactionUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        if "kind" in self.model_fields_set and self.kind is None:
            raise ValueError("Kind cannot be null.")
        if "amount" in self.model_fields_set and self.amount is None:
            raise ValueError("Amount cannot be null.")
        if "occurred_at" in self.model_fields_set and self.occurred_at is None:
            raise ValueError("Occurrence time cannot be null.")
        if "category_id" in self.model_fields_set and "category" in self.model_fields_set:
            raise ValueError("Provide category_id or legacy category, not both.")
        return self


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    category_id: UUID | None
    kind: Literal["income", "expense"]
    amount: Decimal
    category: str | None
    description: str | None
    occurred_at: datetime
