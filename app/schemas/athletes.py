from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AthleteCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    email: EmailStr
    position: str | None = Field(None, max_length=64)
    team_ids: list[int] = Field(default_factory=list)


class AthleteUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    email: EmailStr | None = None
    position: str | None = Field(None, max_length=64)
    team_ids: list[int] | None = None


class AthleteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    person_id: int
    name: str
    email: str
    position: str | None
    team_ids: list[int]
