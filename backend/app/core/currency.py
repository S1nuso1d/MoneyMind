from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime

import httpx
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ExchangeRate

EXCHANGE_RATE_PROVIDER = "open-er-api"
EXCHANGE_RATE_CACHE_TTL = timedelta(hours=6)
EXCHANGE_RATE_MAX_STALE_AGE = timedelta(hours=72)
EXCHANGE_RATE_SOURCE_STALE_AFTER = timedelta(hours=36)


class CurrencyRateError(RuntimeError):
    """Raised when an exchange rate cannot be retrieved or validated."""


async def fetch_exchange_rates(
    base: str, symbols: list[str]
) -> tuple[str, dict[str, Decimal]]:
    """Fetch units of each quote currency per one base currency unit."""
    normalized_base = base.strip().upper()
    requested = sorted({symbol.strip().upper() for symbol in symbols if symbol.strip()})
    if not requested:
        return "", {normalized_base: Decimal("1")}
    if normalized_base in requested:
        requested.remove(normalized_base)
    if not requested:
        return "", {normalized_base: Decimal("1")}

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(
                f"https://open.er-api.com/v6/latest/{normalized_base}"
            )
            response.raise_for_status()
            payload = response.json()
        if payload.get("result") != "success":
            raise ValueError("Exchange rate provider returned an unsuccessful response.")

        provider_rates = payload.get("rates", {})
        rates: dict[str, Decimal] = {}
        for code in requested:
            if code not in provider_rates:
                continue
            rate = Decimal(str(provider_rates[code]))
            if not rate.is_finite() or rate <= 0:
                raise ValueError(f"Invalid exchange rate for {code}.")
            rates[code] = rate
    except (
        httpx.HTTPError,
        ValueError,
        InvalidOperation,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        raise CurrencyRateError("Exchange rate provider is unavailable.") from exc

    missing = set(requested) - set(rates)
    if missing:
        raise CurrencyRateError(
            f"Exchange rates unavailable for: {', '.join(sorted(missing))}."
        )
    rates[normalized_base] = Decimal("1")
    return str(payload.get("time_last_update_utc", "")), rates


def parse_provider_timestamp(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


async def get_cached_exchange_rates(
    session: AsyncSession,
    base: str,
    symbols: list[str],
    *,
    now: datetime | None = None,
) -> tuple[str, dict[str, Decimal], bool]:
    """Return fresh cached rates, refresh them, or use a bounded stale fallback."""
    normalized_base = base.strip().upper()
    requested = sorted(
        {symbol.strip().upper() for symbol in symbols if symbol.strip()}
        - {normalized_base}
    )
    if not requested:
        return "", {normalized_base: Decimal("1")}, False

    current_time = _as_utc(now or datetime.now(UTC))
    # Serialize refreshes for one base currency. The lock is transaction-scoped,
    # so it is automatically released when this request commits or its session closes.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
        {"lock_key": f"{EXCHANGE_RATE_PROVIDER}:{normalized_base}"},
    )

    statement = (
        select(ExchangeRate)
        .where(
            ExchangeRate.base_currency == normalized_base,
            ExchangeRate.quote_currency.in_(requested),
            ExchangeRate.provider == EXCHANGE_RATE_PROVIDER,
        )
        .order_by(ExchangeRate.fetched_at.desc())
    )
    result = await session.execute(statement)
    cached_rows = result.scalars().all()
    latest: dict[str, ExchangeRate] = {}
    for row in cached_rows:
        latest.setdefault(row.quote_currency, row)

    has_all_cached = len(latest) == len(requested)
    cache_is_fresh = has_all_cached and all(
        _as_utc(row.fetched_at) >= current_time - EXCHANGE_RATE_CACHE_TTL
        and _source_is_acceptable(row.provider_updated_at, current_time)
        for row in latest.values()
    )
    if cache_is_fresh:
        return (
            _cached_rate_date(latest.values()),
            {
                **{code: row.rate for code, row in latest.items()},
                normalized_base: Decimal("1"),
            },
            _has_stale_source(latest.values(), current_time),
        )

    try:
        provider_date, fetched_rates = await fetch_exchange_rates(
            normalized_base, requested
        )
        provider_updated_at = parse_provider_timestamp(provider_date)
        if provider_updated_at is None:
            raise CurrencyRateError("Exchange rate provider returned an invalid timestamp.")
        if provider_updated_at > current_time + timedelta(minutes=15):
            raise CurrencyRateError("Exchange rate provider returned a future timestamp.")
        if not _source_is_acceptable(provider_updated_at, current_time):
            raise CurrencyRateError("Exchange rate provider data is too old.")
        for code in requested:
            session.add(
                ExchangeRate(
                    base_currency=normalized_base,
                    quote_currency=code,
                    rate=fetched_rates[code],
                    provider=EXCHANGE_RATE_PROVIDER,
                    provider_updated_at=provider_updated_at,
                    fetched_at=current_time,
                )
            )
        await session.commit()
        return (
            provider_date,
            {**fetched_rates, normalized_base: Decimal("1")},
            _is_source_stale(provider_updated_at, current_time),
        )
    except CurrencyRateError:
        stale_is_acceptable = has_all_cached and all(
            _as_utc(row.fetched_at) >= current_time - EXCHANGE_RATE_MAX_STALE_AGE
            and _source_is_acceptable(row.provider_updated_at, current_time)
            for row in latest.values()
        )
        if not stale_is_acceptable:
            raise
        return (
            _cached_rate_date(latest.values()),
            {
                **{code: row.rate for code, row in latest.items()},
                normalized_base: Decimal("1"),
            },
            True,
        )


async def get_conversion_rate(source: str, target: str) -> Decimal | None:
    """Return units of source currency per one target currency unit."""
    normalized_source = source.strip().upper()
    normalized_target = target.strip().upper()
    if normalized_source == normalized_target:
        return Decimal("1")
    try:
        _, rates = await fetch_exchange_rates(normalized_target, [normalized_source])
    except CurrencyRateError:
        return None
    return rates.get(normalized_source)


def _is_source_stale(updated_at: datetime | None, now: datetime) -> bool:
    return updated_at is not None and _as_utc(updated_at) < (
        now - EXCHANGE_RATE_SOURCE_STALE_AFTER
    )


def _source_is_acceptable(updated_at: datetime | None, now: datetime) -> bool:
    return updated_at is None or _as_utc(updated_at) >= (
        now - EXCHANGE_RATE_MAX_STALE_AGE
    )


def _has_stale_source(rows: Iterable[ExchangeRate], now: datetime) -> bool:
    return any(_is_source_stale(row.provider_updated_at, now) for row in rows)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _cached_rate_date(rows: Iterable[ExchangeRate]) -> str:
    timestamps = [row.provider_updated_at for row in rows if row.provider_updated_at]
    if timestamps:
        return max(_as_utc(value) for value in timestamps).isoformat()
    fetched = max(_as_utc(row.fetched_at) for row in rows)
    return fetched.isoformat()
