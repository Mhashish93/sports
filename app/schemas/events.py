from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EventBase(BaseModel):
    team_id: int
    event_type: Literal["practice", "competition"]
    starts_at: datetime
    location: str = Field(..., min_length=1, max_length=512)
    description: str | None = None
    opposing_team: str | None = Field(None, max_length=255)


class EventCreate(EventBase):
    idempotency_key: str | None = Field(None, max_length=64)


class EventUpdate(BaseModel):
    team_id: int | None = None
    event_type: Literal["practice", "competition"] | None = None
    starts_at: datetime | None = None
    location: str | None = Field(None, min_length=1, max_length=512)
    description: str | None = None
    opposing_team: str | None = Field(None, max_length=255)


class EventRead(EventBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    team_name: str
    created_by_coach_id: int
    created_at: datetime
    idempotency_key: str | None
