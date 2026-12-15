from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.currency_codes import (
    currency_minor_units,
    format_currency_amount,
    is_iso4217_currency,
    normalize_currency_code,
    quantize_currency_amount,
)
from app.schemas.account import AccountCreate
from app.schemas.preferences import PreferencesUpdate
from app.schemas.planning import GoalCreate


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("USD", "USD"), ("eur", "EUR"), (" JPY ", "JPY")],
)
def test_normalize_currency_code_accepts_iso_4217_codes(raw, expected):
    assert normalize_currency_code(raw) == expected


@pytest.mark.parametrize("raw", ["US", "ZZZ", "ABC", ""])
def test_normalize_currency_code_rejects_unknown_codes(raw):
    with pytest.raises(ValueError, match="ISO 4217"):
        normalize_currency_code(raw)


def test_is_iso4217_currency_reports_registry_membership():
    assert is_iso4217_currency("EUR") is True
    assert is_iso4217_currency("ZZZ") is False


@pytest.mark.parametrize(("currency", "digits"), [("JPY", 0), ("EUR", 2), ("KWD", 3)])
def test_currency_minor_units_follow_currency_metadata(currency, digits):
    assert currency_minor_units(currency) == digits


@pytest.mark.parametrize(
    ("amount", "currency", "expected"),
    [
        (Decimal("123.5"), "JPY", Decimal("124")),
        (Decimal("1.2345"), "KWD", Decimal("1.235")),
        (Decimal("1.005"), "EUR", Decimal("1.01")),
    ],
)
def test_quantize_currency_amount_uses_half_up_minor_units(amount, currency, expected):
    assert quantize_currency_amount(amount, currency) == expected


def test_format_currency_amount_uses_currency_specific_precision():
    assert format_currency_amount(Decimal("123.5"), "JPY") == "124 JPY"
    assert format_currency_amount(Decimal("1.2345"), "KWD") == "1.235 KWD"
    assert format_currency_amount(Decimal("1.005"), "EUR") == "1.01 EUR"


def test_account_and_preferences_schemas_normalize_iso_currency_codes():
    assert AccountCreate(name="Cash", currency="usd").currency == "USD"
    assert PreferencesUpdate(display_currency="eur").display_currency == "EUR"


@pytest.mark.parametrize(
    "model_data",
    [
        {"name": "Cash", "currency": "ZZZ"},
        {
            "name": "Goal",
            "target_amount": "100",
            "currency": "ZZZ",
            "due_date": date(2027, 1, 1),
        },
    ],
)
def test_financial_schemas_reject_unknown_currency_codes(model_data):
    model = GoalCreate if "target_amount" in model_data else AccountCreate
    with pytest.raises(ValidationError):
        model(**model_data)
