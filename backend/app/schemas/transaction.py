from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TransactionCreate(BaseModel):
    account_id: UUID
    kind: Literal["income", "expense"]
    amount: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    category: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    occurred_at: datetime | None = None


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    kind: Literal["income", "expense"]
    amount: Decimal
    category: str | None
    description: str | None
    occurred_at: datetime
