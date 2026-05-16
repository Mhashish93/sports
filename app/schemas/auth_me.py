from pydantic import BaseModel, ConfigDict, Field


class AuthMe(BaseModel):
    """Who am I in this app (requires Supabase session or dev person header)."""

    model_config = ConfigDict(from_attributes=True)

    person_id: int | None = None
    email: str | None = None
    name: str | None = None
    auth_subject: str | None = None
    is_platform_admin: bool = False
    coach_id: int | None = None
    athlete_id: int | None = None
