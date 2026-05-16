from pydantic import BaseModel, ConfigDict, Field

from app.catalog.constants import League, Sport


class TeamRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    league: str | None
    sport: str | None


class TeamCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    league: League
    sport: Sport


class TeamUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    league: League | None = None
    sport: Sport | None = None
