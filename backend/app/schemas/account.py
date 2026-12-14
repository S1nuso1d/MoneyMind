from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class AccountRead(BaseModel):
    account_id: UUID
    name: str
    currency: str
    opening_balance: Decimal
