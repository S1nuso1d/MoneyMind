from decimal import Decimal

from pydantic import BaseModel, ConfigDict, model_validator

from app.core.currency_codes import CurrencyCode


class PreferencesRead(BaseModel):
    display_currency: str


class PreferencesUpdate(BaseModel):
    display_currency: CurrencyCode

    model_config = ConfigDict(str_strip_whitespace=True)


class ExchangeRatesRead(BaseModel):
    model_config = ConfigDict(json_encoders={Decimal: str})

    base: str
    date: str
    rates: dict[str, Decimal]
    stale: bool = False

    @model_validator(mode="after")
    def include_base_rate(self) -> "ExchangeRatesRead":
        self.rates.setdefault(self.base, Decimal("1"))
        return self
