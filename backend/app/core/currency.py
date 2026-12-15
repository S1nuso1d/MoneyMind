from __future__ import annotations

from decimal import Decimal, InvalidOperation

import httpx


class CurrencyRateError(RuntimeError):
    """Raised when a current exchange rate cannot be retrieved."""


async def fetch_exchange_rates(
    base: str, symbols: list[str]
) -> tuple[str, dict[str, Decimal]]:
    """Fetch units of each symbol per one base unit without binary-float arithmetic."""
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


async def get_conversion_rate(source: str, target: str) -> Decimal | None:
    """Return units of source currency per one target currency."""
    normalized_source = source.strip().upper()
    normalized_target = target.strip().upper()
    if normalized_source == normalized_target:
        return Decimal("1")
    try:
        _, rates = await fetch_exchange_rates(normalized_target, [normalized_source])
    except CurrencyRateError:
        return None
    return rates.get(normalized_source)
