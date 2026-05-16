from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.catalog.constants import PaymentTier


class CoachMe(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    person_id: int
    name: str
    email: str
    auth_subject: str | None
    notes: str | None
    payment_tier: str | None
    subscription_id: str | None
    team_ids: list[int] = Field(default_factory=list)


class CoachCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    notes: str | None = Field(None, max_length=10_000)
    payment_tier: PaymentTier | None = None
    team_ids: list[int] = Field(..., min_length=1, description="At least one team to assign this coach to.")


class CoachUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    notes: str | None = Field(None, max_length=10_000)
    payment_tier: PaymentTier | None = None
    team_ids: list[int] | None = Field(None, description="When set, replaces all team assignments.")

    @field_validator("team_ids")
    @classmethod
    def team_ids_not_empty_when_set(cls, v: list[int] | None) -> list[int] | None:
        if v is not None and len(v) == 0:
            raise ValueError("team_ids cannot be empty; omit the field to leave assignments unchanged.")
        return v
