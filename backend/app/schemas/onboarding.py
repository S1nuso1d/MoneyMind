from datetime import datetime

from pydantic import BaseModel, ConfigDict


class OnboardingStatusRead(BaseModel):
    completed: bool
    completed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class OnboardingStatusUpdate(BaseModel):
    completed: bool
