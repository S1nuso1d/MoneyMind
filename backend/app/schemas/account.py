from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.currency_codes import CurrencyCode, validate_currency_amount


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    currency: CurrencyCode = "RUB"
    opening_balance: Decimal = Field(
        default=Decimal("0.0000"), ge=0, max_digits=19, decimal_places=4
    )

    model_config = ConfigDict(str_strip_whitespace=True)

    @model_validator(mode="after")
    def validate_opening_balance_precision(self) -> "AccountCreate":
        validate_currency_amount(self.opening_balance, self.currency)
        return self


class AccountRead(BaseModel):
    account_id: UUID
    name: str
    currency: str
    opening_balance: Decimal
