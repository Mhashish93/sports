"""Platform admin invites — HTTP layer; ``app.services.admin_invites_service``."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_platform_admin
from app.db.models import Invite, Person
from app.db.session import get_db
from app.schemas.invites import AdminInviteCreate, InviteRead
from app.services import admin_invites_service as admin_inv_svc

router = APIRouter()


@router.get("/invites", response_model=list[InviteRead])
async def list_invites(
    session: AsyncSession = Depends(get_db),
    _admin: Person = Depends(require_platform_admin),
    pending_only: bool = Query(default=True),
) -> list[Invite]:
    return await admin_inv_svc.list_invites(session, pending_only=pending_only)


@router.post("/invites", response_model=InviteRead, status_code=status.HTTP_201_CREATED)
async def create_admin_invite(
    body: AdminInviteCreate,
    session: AsyncSession = Depends(get_db),
    admin: Person = Depends(require_platform_admin),
) -> Invite:
    return await admin_inv_svc.create_admin_invite(session, admin, body)
