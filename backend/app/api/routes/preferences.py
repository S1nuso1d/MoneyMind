from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_telegram_user
from app.core.currency import CurrencyRateError, get_cached_exchange_rates
from app.core.currency_codes import normalize_currency_code
from app.db.session import get_db_session
from app.models import User
from app.schemas.preferences import ExchangeRatesRead, PreferencesRead, PreferencesUpdate

router = APIRouter(prefix="/settings", tags=["settings"])
CurrentUser = Annotated[User, Depends(get_current_telegram_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


@router.get("/preferences", response_model=PreferencesRead)
async def get_preferences(user: CurrentUser) -> PreferencesRead:
    return PreferencesRead(display_currency=user.display_currency)


@router.patch("/preferences", response_model=PreferencesRead)
async def update_preferences(
    payload: PreferencesUpdate,
    user: CurrentUser,
    session: DatabaseSession,
) -> PreferencesRead:
    user.display_currency = payload.display_currency
    await session.commit()
    await session.refresh(user)
    return PreferencesRead(display_currency=user.display_currency)


@router.get("/exchange-rates", response_model=ExchangeRatesRead)
async def get_exchange_rates(
    session: DatabaseSession,
    base: Annotated[str, Query(min_length=3, max_length=3)] = "RUB",
    symbols: Annotated[str, Query(min_length=3, max_length=100)] = "EUR,USD",
) -> ExchangeRatesRead:
    try:
        base = normalize_currency_code(base)
        requested = sorted(
            {normalize_currency_code(item) for item in symbols.split(",") if item.strip()}
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide valid ISO 4217 currency codes.",
        ) from exc
    if not requested:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide at least one ISO 4217 currency code.",
        )
    if base in requested:
        requested.remove(base)

    try:
        updated_at, rates, stale = await get_cached_exchange_rates(
            session, base, requested
        )
    except CurrencyRateError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Не удалось получить актуальные курсы валют. Повторите попытку позже.",
        ) from exc

    return ExchangeRatesRead(
        base=base,
        date=updated_at,
        rates=rates,
        stale=stale,
    )
