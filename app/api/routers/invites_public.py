"""Invite redemption — HTTP + JWT decode; logic ``app.services.invites_redeem_service``."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import decode_bearer_access_token
from app.db.session import get_db
from app.schemas.auth_me import AuthMe
from app.schemas.invites import InviteRedeem
from app.services import invites_redeem_service as redeem_svc

router = APIRouter()


@router.post("/redeem", response_model=AuthMe)
async def redeem_invite(
    body: InviteRedeem,
    session: AsyncSession = Depends(get_db),
    authorization: str | None = Header(None),
) -> AuthMe:
    payload = decode_bearer_access_token(authorization)
    sub = payload.get("sub")
    jwt_email = payload.get("email")
    if not sub or not isinstance(sub, str):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Token missing sub")
    if not jwt_email or not isinstance(jwt_email, str):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Access token has no email claim. Use your account primary email.",
        )
    jwt_email_n = jwt_email.lower().strip()
    token = body.token.strip()
    return await redeem_svc.redeem_invite(session, token=token, sub=sub, jwt_email_n=jwt_email_n)
