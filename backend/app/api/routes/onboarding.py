from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.models import User
from app.schemas.onboarding import OnboardingStatusRead, OnboardingStatusUpdate

router = APIRouter(prefix="/onboarding", tags=["onboarding"])

CurrentUser = Annotated[User, Depends(get_current_telegram_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


def serialize_status(user: User) -> OnboardingStatusRead:
    return OnboardingStatusRead(
        completed=user.onboarding_completed_at is not None,
        completed_at=user.onboarding_completed_at,
    )


@router.get(
    "/status",
    response_model=OnboardingStatusRead,
    summary="Get the current user's onboarding status",
)
async def get_onboarding_status(user: CurrentUser) -> OnboardingStatusRead:
    return serialize_status(user)


@router.patch(
    "/status",
    response_model=OnboardingStatusRead,
    summary="Update the current user's onboarding status",
)
async def update_onboarding_status(
    payload: OnboardingStatusUpdate,
    user: CurrentUser,
    session: DatabaseSession,
) -> OnboardingStatusRead:
    if payload.completed:
        # Keep the original completion time when the request is repeated.
        if user.onboarding_completed_at is None:
            user.onboarding_completed_at = datetime.now(UTC)
    else:
        user.onboarding_completed_at = None

    await session.commit()
    await session.refresh(user)
    return serialize_status(user)
