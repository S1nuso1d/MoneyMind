from pydantic import BaseModel, ConfigDict, Field, model_validator


class PreferencesRead(BaseModel):
    display_currency: str


class PreferencesUpdate(BaseModel):
    display_currency: str = Field(pattern=r"^[A-Z]{3}$")

    model_config = ConfigDict(str_strip_whitespace=True)


class ExchangeRatesRead(BaseModel):
    base: str
    date: str
    rates: dict[str, float]

    @model_validator(mode="after")
    def include_base_rate(self) -> "ExchangeRatesRead":
        self.rates.setdefault(self.base, 1.0)
        return self
