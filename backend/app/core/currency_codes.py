from __future__ import annotations

from decimal import InvalidOperation, ROUND_HALF_UP, Decimal
from typing import Annotated

import pycountry
from babel.numbers import get_currency_precision
from pydantic import AfterValidator, StringConstraints


def normalize_currency_code(value: str) -> str:
    """Normalize and validate a currency code against the ISO 4217 registry."""
    code = value.strip().upper()
    if len(code) != 3 or pycountry.currencies.get(alpha_3=code) is None:
        raise ValueError("Currency must be a valid ISO 4217 code.")
    return code


def is_iso4217_currency(value: str) -> bool:
    """Return whether a value identifies a currency in the ISO 4217 registry."""
    try:
        normalize_currency_code(value)
    except (AttributeError, ValueError):
        return False
    return True


def currency_minor_units(currency: str) -> int:
    """Return the CLDR minor-unit precision used for currency presentation."""
    return get_currency_precision(normalize_currency_code(currency))


def quantize_currency_amount(amount: Decimal, currency: str) -> Decimal:
    """Round a display amount to the currency's standard minor-unit precision."""
    digits = currency_minor_units(currency)
    quantum = Decimal(1).scaleb(-digits)
    return amount.quantize(quantum, rounding=ROUND_HALF_UP)


def validate_currency_amount(amount: Decimal, currency: str) -> Decimal:
    """Reject monetary values that exceed the ISO currency's minor-unit precision."""
    if not amount.is_finite():
        raise ValueError("Amount must be a finite decimal value.")
    code = normalize_currency_code(currency)
    digits = currency_minor_units(code)
    quantum = Decimal(1).scaleb(-digits)
    try:
        rounded = amount.quantize(quantum, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("Amount exceeds supported precision.") from exc
    if amount != rounded:
        raise ValueError(
            f"{code} supports at most {digits} decimal places. "
            "Adjust the amount before saving."
        )
    return amount


def format_currency_amount(amount: Decimal, currency: str) -> str:
    """Format an amount with the currency's standard number of decimal places."""
    code = normalize_currency_code(currency)
    rounded = quantize_currency_amount(amount, code)
    digits = currency_minor_units(code)
    return f"{rounded:.{digits}f} {code}"


CurrencyCode = Annotated[
    str,
    StringConstraints(strip_whitespace=True),
    AfterValidator(normalize_currency_code),
]
