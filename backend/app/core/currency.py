from __future__ import annotations

import httpx


class CurrencyRateError(RuntimeError):
    """Raised when a current exchange rate cannot be retrieved."""


async def fetch_exchange_rates(base: str, symbols: list[str]) -> tuple[str, dict[str, float]]:
    """Fetch latest exchange rates, returning units of each symbol per one base unit."""
    requested = sorted({symbol.strip().upper() for symbol in symbols if symbol.strip()})
    if not requested:
        return "", {base: 1.0}
    if base in requested:
        requested.remove(base)
    if not requested:
        return "", {base: 1.0}

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(f"https://open.er-api.com/v6/latest/{base}")
            response.raise_for_status()
            payload = response.json()
        if payload.get("result") != "success":
            raise ValueError("Exchange rate provider returned an unsuccessful response.")
        provider_rates = payload.get("rates", {})
        rates = {code: float(provider_rates[code]) for code in requested if code in provider_rates}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise CurrencyRateError("Exchange rate provider is unavailable.") from exc

    missing = set(requested) - set(rates)
    if missing:
        raise CurrencyRateError(f"Exchange rates unavailable for: {', '.join(sorted(missing))}.")
    rates[base] = 1.0
    return str(payload.get("time_last_update_utc", "")), rates


async def get_conversion_rate(source: str, target: str) -> float | None:
    """Return units of source currency per one target currency."""
    if source == target:
        return 1.0
    try:
        _, rates = await fetch_exchange_rates(target, [source])
    except CurrencyRateError:
        return None
    return rates.get(source)
