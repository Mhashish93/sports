from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator


class AdminInviteCreate(BaseModel):
    email: EmailStr
    kind: Literal["coach", "admin"]
    display_name: str | None = Field(None, max_length=255)
    team_id: int | None = Field(None, description="Required when kind is coach: team the coach is assigned to on redeem.")

    @model_validator(mode="after")
    def team_matches_kind(self) -> AdminInviteCreate:
        if self.kind == "coach" and self.team_id is None:
            raise ValueError("team_id is required for coach invites")
        if self.kind == "admin" and self.team_id is not None:
            raise ValueError("team_id must not be set for admin invites")
        return self


class CoachAthleteInviteCreate(BaseModel):
    email: EmailStr
    team_id: int
    display_name: str | None = Field(None, max_length=255)


class InviteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    token: str
    email: str
    kind: str
    display_name: str | None
    team_id: int | None
    invited_by_person_id: int | None
    expires_at: datetime
    consumed_at: datetime | None


class InviteRedeem(BaseModel):
    token: str = Field(..., min_length=32, max_length=40)
