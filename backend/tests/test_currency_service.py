from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.bot.finance import convert_amount_for_display, get_user_display_currency
from app.core.currency import (
    CurrencyRateError,
    fetch_exchange_rates,
    get_conversion_rate,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeClient:
    payload = {
        "result": "success",
        "time_last_update_utc": "Tue, 15 Dec 2026 00:00:01 +0000",
        "rates": {"EUR": 0.01, "USD": 0.011},
    }

    def __init__(self, *args, **kwargs):
        self.get_called = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, *args, **kwargs):
        self.get_called = True
        return FakeResponse(self.payload)


@pytest.mark.asyncio
async def test_fetch_exchange_rates_returns_requested_rates(monkeypatch):
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", FakeClient)
    updated_at, rates = await fetch_exchange_rates("RUB", ["EUR", "USD"])
    assert updated_at.startswith("Tue, 15 Dec")
    assert rates == {"EUR": Decimal("0.01"), "USD": Decimal("0.011"), "RUB": Decimal("1")}


@pytest.mark.asyncio
async def test_fetch_exchange_rates_returns_base_without_network(monkeypatch):
    class UnexpectedClient(FakeClient):
        async def get(self, *args, **kwargs):
            raise AssertionError("Network must not be used for base currency only.")
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", UnexpectedClient)
    updated_at, rates = await fetch_exchange_rates("RUB", ["RUB"])
    assert updated_at == ""
    assert rates == {"RUB": 1.0}


@pytest.mark.asyncio
async def test_fetch_exchange_rates_returns_base_for_empty_symbols():
    updated_at, rates = await fetch_exchange_rates("RUB", [])
    assert updated_at == ""
    assert rates == {"RUB": 1.0}


@pytest.mark.asyncio
async def test_fetch_exchange_rates_maps_http_errors(monkeypatch):
    class FailedClient(FakeClient):
        async def get(self, *args, **kwargs):
            raise httpx.ConnectError("offline")
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", FailedClient)
    with pytest.raises(CurrencyRateError):
        await fetch_exchange_rates("RUB", ["EUR"])


@pytest.mark.asyncio
async def test_fetch_exchange_rates_maps_provider_error(monkeypatch):
    class FailedPayloadClient(FakeClient):
        payload = {"result": "error", "rates": {}}
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", FailedPayloadClient)
    with pytest.raises(CurrencyRateError):
        await fetch_exchange_rates("RUB", ["EUR"])


@pytest.mark.asyncio
async def test_fetch_exchange_rates_maps_missing_currency(monkeypatch):
    class MissingCurrencyClient(FakeClient):
        payload = {"result": "success", "rates": {"USD": 1.0}}
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", MissingCurrencyClient)
    with pytest.raises(CurrencyRateError):
        await fetch_exchange_rates("RUB", ["EUR"])


@pytest.mark.asyncio
async def test_fetch_exchange_rates_maps_malformed_provider_payload(monkeypatch):
    class MalformedClient(FakeClient):
        payload = None
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", MalformedClient)
    with pytest.raises(CurrencyRateError):
        await fetch_exchange_rates("RUB", ["EUR"])


@pytest.mark.asyncio
async def test_get_conversion_rate_returns_one_for_same_currency():
    assert await get_conversion_rate("RUB", "RUB") == 1.0


@pytest.mark.asyncio
async def test_get_conversion_rate_returns_none_when_provider_fails(monkeypatch):
    async def fail(*args, **kwargs):
        raise CurrencyRateError("offline")
    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", fail)
    assert await get_conversion_rate("EUR", "RUB") is None


@pytest.mark.asyncio
async def test_get_conversion_rate_returns_requested_pair(monkeypatch):
    async def rates(base, symbols):
        return "today", {symbols[0]: 95.0, base: 1.0}
    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", rates)
    assert await get_conversion_rate("EUR", "RUB") == 95.0


@pytest.mark.asyncio
async def test_convert_amount_for_display_converts_using_decimal(monkeypatch):
    monkeypatch.setattr("app.bot.finance.get_conversion_rate", AsyncMock(return_value=2.0))
    amount = await convert_amount_for_display(Decimal("100.00"), "EUR", "USD")
    assert amount == Decimal("50.0000")


@pytest.mark.asyncio
async def test_convert_amount_for_display_returns_none_without_rate(monkeypatch):
    monkeypatch.setattr("app.bot.finance.get_conversion_rate", AsyncMock(return_value=None))
    amount = await convert_amount_for_display(Decimal("100.00"), "EUR", "USD")
    assert amount is None


@pytest.mark.asyncio
async def test_get_user_display_currency_returns_saved_preference():
    user = SimpleNamespace(display_currency="USD")

    class Session:
        async def scalar(self, statement):
            return user

    assert await get_user_display_currency(Session(), 123) == "USD"


@pytest.mark.asyncio
async def test_get_user_display_currency_defaults_when_user_missing():
    class Session:
        async def scalar(self, statement):
            return None

    assert await get_user_display_currency(Session(), 123) == "RUB"
