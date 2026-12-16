from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.main import app

client = TestClient(app)


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self):
        self.committed = False
        self.rows = []

    async def execute(self, statement, params=None):
        return FakeResult(self.rows)

    def add(self, instance):
        self.rows.append(instance)

    async def commit(self):
        self.committed = True

    async def refresh(self, instance):
        return None


def override_user(user):
    async def dependency():
        return user
    return dependency


def override_session(session):
    async def dependency():
        yield session
    return dependency


@pytest.fixture(autouse=True)
def default_database_session():
    app.dependency_overrides[get_db_session] = override_session(FakeSession())
    yield
    app.dependency_overrides.clear()


def test_get_preferences_returns_saved_display_currency():
    user = SimpleNamespace(id="user-id", display_currency="EUR")
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    try:
        response = client.get("/api/v1/settings/preferences")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json() == {"display_currency": "EUR"}


def test_update_preferences_persists_display_currency():
    user = SimpleNamespace(id="user-id", display_currency="RUB")
    session = FakeSession()
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    app.dependency_overrides[get_db_session] = override_session(session)
    try:
        response = client.patch(
            "/api/v1/settings/preferences", json={"display_currency": "USD"}
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json() == {"display_currency": "USD"}
    assert user.display_currency == "USD"
    assert session.committed is True


@pytest.mark.parametrize("payload", [{}, {"display_currency": "US"}, {"display_currency": "ZZZ"}])
def test_update_preferences_rejects_invalid_currency(payload):
    user = SimpleNamespace(id="user-id", display_currency="RUB")
    app.dependency_overrides[get_current_telegram_user] = override_user(user)
    try:
        response = client.patch("/api/v1/settings/preferences", json=payload)
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeClient:
    payload = {"result": "success", "time_last_update_utc": "Tue, 15 Dec 2026 00:00:01 +0000",
               "rates": {"EUR": 0.01, "USD": 0.011}}

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, *args, **kwargs):
        return FakeResponse(self.payload)


def test_exchange_rates_returns_requested_rates(monkeypatch):
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", FakeClient)
    response = client.get("/api/v1/settings/exchange-rates?base=RUB&symbols=EUR,USD")
    assert response.status_code == 200
    assert response.json()["base"] == "RUB"
    assert response.json()["rates"] == {"EUR": "0.01", "USD": "0.011", "RUB": "1"}


def test_exchange_rates_returns_one_for_base_currency_without_network():
    response = client.get("/api/v1/settings/exchange-rates?base=RUB&symbols=RUB")
    assert response.status_code == 200
    assert response.json()["rates"] == {"RUB": "1"}


def test_exchange_rates_rejects_invalid_symbols():
    response = client.get("/api/v1/settings/exchange-rates?base=RUB&symbols=xx!")
    assert response.status_code == 422


def test_exchange_rates_normalizes_lowercase_currency_codes(monkeypatch):
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", FakeClient)
    response = client.get("/api/v1/settings/exchange-rates?base=usd&symbols=eur")
    assert response.status_code == 200
    assert response.json()["base"] == "USD"
    assert response.json()["rates"]["EUR"] == "0.01"


@pytest.mark.parametrize(
    "query",
    ["base=ZZZ&symbols=EUR", "base=RUB&symbols=ZZZ"],
)
def test_exchange_rates_rejects_non_iso_currency_codes(query):
    response = client.get(f"/api/v1/settings/exchange-rates?{query}")
    assert response.status_code == 422


def test_exchange_rates_reports_provider_failure(monkeypatch):
    class FailedClient(FakeClient):
        async def get(self, *args, **kwargs):
            raise httpx.ConnectError("offline")
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", FailedClient)
    response = client.get("/api/v1/settings/exchange-rates?base=RUB&symbols=EUR")
    assert response.status_code == 503


def test_exchange_rates_reports_unsupported_currency(monkeypatch):
    class MissingCurrencyClient(FakeClient):
        payload = {"result": "success", "time_last_update_utc": "today", "rates": {"USD": 1.0}}
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", MissingCurrencyClient)
    response = client.get("/api/v1/settings/exchange-rates?base=RUB&symbols=EUR")
    assert response.status_code == 503


def test_exchange_rates_reports_unsuccessful_provider_payload(monkeypatch):
    class UnsuccessfulClient(FakeClient):
        payload = {"result": "error", "rates": {}}
    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", UnsuccessfulClient)
    response = client.get("/api/v1/settings/exchange-rates?base=RUB&symbols=EUR")
    assert response.status_code == 503


@pytest.mark.parametrize("rate", [0, -1, "NaN", "Infinity", "not-a-rate"])
def test_exchange_rates_rejects_non_positive_or_non_finite_provider_values(monkeypatch, rate):
    class InvalidRateClient(FakeClient):
        payload = {
            "result": "success",
            "time_last_update_utc": "today",
            "rates": {"EUR": rate},
        }

    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", InvalidRateClient)
    response = client.get("/api/v1/settings/exchange-rates?base=RUB&symbols=EUR")
    assert response.status_code == 503



@pytest.mark.asyncio
async def test_fetch_exchange_rates_preserves_decimal_precision(monkeypatch):
    from app.core.currency import fetch_exchange_rates

    class PreciseRateClient(FakeClient):
        payload = {
            "result": "success",
            "time_last_update_utc": "today",
            "rates": {"EUR": "0.123456789123456789"},
        }

    monkeypatch.setattr("app.core.currency.httpx.AsyncClient", PreciseRateClient)
    _, rates = await fetch_exchange_rates("RUB", ["EUR"])

    assert rates["EUR"] == Decimal("0.123456789123456789")
    assert isinstance(rates["EUR"], Decimal)
