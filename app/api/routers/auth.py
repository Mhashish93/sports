"""Auth identity — JWT decode stays here; assembly in ``app.services.auth_identity_service``."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import decode_bearer_access_token
from app.db.session import get_db
from app.schemas.auth_me import AuthMe
from app.services import auth_identity_service as auth_id_svc

router = APIRouter()


@router.get("/me", response_model=AuthMe)
async def auth_me(
    session: AsyncSession = Depends(get_db),
    authorization: str | None = Header(None),
) -> AuthMe:
    if not authorization or not authorization.lower().startswith("bearer "):
        return auth_id_svc.empty_auth_me()

    payload = decode_bearer_access_token(authorization)
    return await auth_id_svc.auth_me_from_payload(session, payload)
