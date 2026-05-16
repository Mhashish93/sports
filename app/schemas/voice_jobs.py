from datetime import datetime

from pydantic import BaseModel, ConfigDict


class VoiceJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    coach_id: int
    bucket: str
    object_key: str
    status: str
    last_error: str | None = None
    created_at: datetime
