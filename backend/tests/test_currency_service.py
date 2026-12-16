from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.bot.finance import convert_amount_for_display, get_user_display_currency
from app.core.currency import (
    CurrencyRateError,
    fetch_exchange_rates,
    get_cached_exchange_rates,
    get_conversion_rate,
    parse_provider_timestamp,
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
    assert await get_conversion_rate(object(), "RUB", "RUB") == Decimal("1")


@pytest.mark.asyncio
async def test_get_conversion_rate_returns_none_when_provider_fails(monkeypatch):
    async def fail(*args, **kwargs):
        raise CurrencyRateError("offline")
    monkeypatch.setattr("app.core.currency.get_cached_exchange_rates", fail)
    assert await get_conversion_rate(object(), "EUR", "RUB") is None


@pytest.mark.asyncio
async def test_get_conversion_rate_returns_requested_pair(monkeypatch):
    async def rates(session, base, symbols):
        return "today", {symbols[0]: Decimal("95"), base: Decimal("1")}, False
    monkeypatch.setattr("app.core.currency.get_cached_exchange_rates", rates)
    assert await get_conversion_rate(object(), "EUR", "RUB") == Decimal("95")


@pytest.mark.asyncio
async def test_convert_amount_for_display_converts_using_decimal(monkeypatch):
    monkeypatch.setattr(
        "app.bot.finance.get_conversion_rate",
        AsyncMock(return_value=Decimal("2")),
    )
    amount = await convert_amount_for_display(
        object(), Decimal("100.00"), "EUR", "USD"
    )
    assert amount == Decimal("50.00")


@pytest.mark.asyncio
async def test_convert_amount_for_display_returns_none_without_rate(monkeypatch):
    monkeypatch.setattr(
        "app.bot.finance.get_conversion_rate", AsyncMock(return_value=None)
    )
    amount = await convert_amount_for_display(
        object(), Decimal("100.00"), "EUR", "USD"
    )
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


class FakeScalarResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeRateSession:
    def __init__(self, rows=None):
        self.rows = list(rows or [])
        self.committed = False
        self.executed_statements = []

    async def execute(self, statement, params=None):
        self.executed_statements.append((str(statement), params))
        return FakeScalarResult(self.rows)

    def add(self, instance):
        self.rows.append(instance)

    async def commit(self):
        self.committed = True


def make_rate_row(rate, fetched_at, provider_updated_at=None, quote="EUR"):
    from app.models import ExchangeRate

    return ExchangeRate(
        base_currency="USD",
        quote_currency=quote,
        rate=Decimal(rate),
        provider="open-er-api",
        provider_updated_at=provider_updated_at,
        fetched_at=fetched_at,
    )


def test_parse_provider_timestamp_handles_valid_and_invalid_values():
    assert parse_provider_timestamp("Tue, 15 Dec 2026 00:00:01 +0000") == datetime(
        2026, 12, 15, 0, 0, 1, tzinfo=UTC
    )
    assert parse_provider_timestamp("not a timestamp") is None
    assert parse_provider_timestamp("") is None


@pytest.mark.asyncio
async def test_cached_exchange_rates_returns_fresh_snapshot_without_provider(monkeypatch):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    row = make_rate_row("0.85", now - timedelta(hours=1), now - timedelta(hours=2))
    session = FakeRateSession([row])

    async def unexpected_fetch(*args, **kwargs):
        raise AssertionError("A fresh snapshot must be served from the database.")

    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", unexpected_fetch)
    date, rates, stale = await get_cached_exchange_rates(
        session, "USD", ["EUR"], now=now
    )

    assert rates == {"EUR": Decimal("0.85"), "USD": Decimal("1")}
    assert date == (now - timedelta(hours=2)).isoformat()
    assert stale is False
    assert session.committed is False
    assert len(session.executed_statements) == 1
    assert all(
        "pg_advisory_xact_lock" not in statement
        for statement, _ in session.executed_statements
    )


@pytest.mark.asyncio
async def test_cached_exchange_rates_persists_provider_snapshot(monkeypatch):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    session = FakeRateSession()

    async def fetch(base, symbols):
        assert base == "USD"
        assert symbols == ["EUR"]
        return "Tue, 15 Dec 2026 00:00:01 +0000", {"EUR": Decimal("0.912345678901")}

    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", fetch)
    date, rates, stale = await get_cached_exchange_rates(
        session, "USD", ["EUR"], now=now
    )

    assert rates["EUR"] == Decimal("0.912345678901")
    assert rates["USD"] == Decimal("1")
    assert date.startswith("Tue, 15 Dec")
    assert stale is False
    assert session.committed is True
    assert any(
        "pg_advisory_xact_lock" in statement
        and params == {"lock_key": "open-er-api:USD"}
        for statement, params in session.executed_statements
    )
    assert len(session.rows) == 1
    assert session.rows[0].fetched_at == now
    assert session.rows[0].provider_updated_at == datetime(
        2026, 12, 15, 0, 0, 1, tzinfo=UTC
    )


@pytest.mark.asyncio
async def test_cached_exchange_rates_uses_bounded_stale_snapshot_on_provider_failure(monkeypatch):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    row = make_rate_row("0.85", now - timedelta(hours=20), now - timedelta(hours=21))
    session = FakeRateSession([row])

    async def failed_fetch(*args, **kwargs):
        raise CurrencyRateError("offline")

    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", failed_fetch)
    _, rates, stale = await get_cached_exchange_rates(
        session, "USD", ["EUR"], now=now
    )

    assert rates["EUR"] == Decimal("0.85")
    assert stale is True


@pytest.mark.asyncio
async def test_cached_exchange_rates_rejects_snapshot_older_than_stale_limit(monkeypatch):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    row = make_rate_row("0.85", now - timedelta(hours=73))
    session = FakeRateSession([row])

    async def failed_fetch(*args, **kwargs):
        raise CurrencyRateError("offline")

    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", failed_fetch)
    with pytest.raises(CurrencyRateError):
        await get_cached_exchange_rates(session, "USD", ["EUR"], now=now)


@pytest.mark.asyncio
async def test_cached_exchange_rates_refreshes_when_any_requested_pair_is_missing(monkeypatch):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    row = make_rate_row("0.85", now - timedelta(hours=1))
    session = FakeRateSession([row])

    async def fetch(base, symbols):
        assert symbols == ["EUR", "GBP"]
        return "Tue, 15 Dec 2026 00:00:01 +0000", {
            "EUR": Decimal("0.86"),
            "GBP": Decimal("0.79"),
        }

    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", fetch)
    _, rates, stale = await get_cached_exchange_rates(
        session, "USD", ["EUR", "GBP"], now=now
    )

    assert rates == {
        "EUR": Decimal("0.86"),
        "GBP": Decimal("0.79"),
        "USD": Decimal("1"),
    }
    assert stale is False
    assert session.committed is True
    assert len(session.rows) == 3


@pytest.mark.asyncio
async def test_cached_exchange_rates_marks_old_provider_snapshot_as_stale(monkeypatch):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    row = make_rate_row(
        "0.85",
        now - timedelta(hours=1),
        now - timedelta(hours=50),
    )
    session = FakeRateSession([row])

    async def unexpected_fetch(*args, **kwargs):
        raise AssertionError("A recent cache entry should not trigger another request.")

    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", unexpected_fetch)
    _, rates, stale = await get_cached_exchange_rates(
        session, "USD", ["EUR"], now=now
    )

    assert rates["EUR"] == Decimal("0.85")
    assert stale is True



@pytest.mark.asyncio
async def test_cached_exchange_rates_rejects_snapshot_without_provider_timestamp(monkeypatch):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    row = make_rate_row("0.85", now - timedelta(hours=1))
    session = FakeRateSession([row])

    async def failed_fetch(*args, **kwargs):
        raise CurrencyRateError("offline")

    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", failed_fetch)
    with pytest.raises(CurrencyRateError):
        await get_cached_exchange_rates(session, "USD", ["EUR"], now=now)


@pytest.mark.asyncio
async def test_cached_exchange_rates_rejects_non_iso_currency_codes():
    with pytest.raises(CurrencyRateError, match="ISO 4217"):
        await get_cached_exchange_rates(FakeRateSession(), "ZZZ", ["EUR"])


@pytest.mark.asyncio
async def test_cached_exchange_rates_rejects_provider_data_older_than_72_hours(monkeypatch):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    session = FakeRateSession()

    async def old_provider_data(base, symbols):
        return (
            (now - timedelta(hours=73)).strftime("%a, %d %b %Y %H:%M:%S +0000"),
            {"EUR": Decimal("0.85")},
        )

    monkeypatch.setattr(
        "app.core.currency.fetch_exchange_rates", old_provider_data
    )
    with pytest.raises(CurrencyRateError):
        await get_cached_exchange_rates(session, "USD", ["EUR"], now=now)


@pytest.mark.asyncio
async def test_cached_exchange_rates_rejects_missing_provider_timestamp(monkeypatch):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    session = FakeRateSession()

    async def missing_timestamp(base, symbols):
        return "", {"EUR": Decimal("0.85")}

    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", missing_timestamp)
    with pytest.raises(CurrencyRateError, match="invalid timestamp"):
        await get_cached_exchange_rates(session, "USD", ["EUR"], now=now)

    assert session.rows == []
    assert session.committed is False


@pytest.mark.asyncio
async def test_cached_exchange_rates_rejects_future_provider_timestamp(monkeypatch):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    session = FakeRateSession()

    async def future_timestamp(base, symbols):
        future = now + timedelta(hours=1)
        return (
            future.strftime("%a, %d %b %Y %H:%M:%S +0000"),
            {"EUR": Decimal("0.85")},
        )

    monkeypatch.setattr("app.core.currency.fetch_exchange_rates", future_timestamp)
    with pytest.raises(CurrencyRateError, match="future timestamp"):
        await get_cached_exchange_rates(session, "USD", ["EUR"], now=now)

    assert session.rows == []
    assert session.committed is False
