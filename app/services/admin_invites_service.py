"""Platform-admin invite listing and creation."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import Invite, Person, Team
from app.schemas.invites import AdminInviteCreate
from app.services.errors import ServiceError


async def list_invites(session: AsyncSession, *, pending_only: bool) -> list[Invite]:
    q = select(Invite).order_by(Invite.id.desc())
    if pending_only:
        q = q.where(Invite.consumed_at.is_(None))
    r = await session.execute(q)
    return list(r.scalars().all())


async def create_admin_invite(session: AsyncSession, admin: Person, body: AdminInviteCreate) -> Invite:
    settings = get_settings()
    email_n = str(body.email).lower().strip()
    existing = await session.execute(select(Person).where(Person.email == email_n))
    person = existing.scalar_one_or_none()
    if person is not None and person.auth_subject:
        raise ServiceError(409, "This email already has a linked Supabase account.")
    if body.kind == "coach":
        tid = await session.scalar(select(Team.id).where(Team.id == body.team_id))
        if tid is None:
            raise ServiceError(400, "Team not found")
    token = str(uuid.uuid4())
    exp = datetime.now(timezone.utc) + timedelta(days=settings.invite_expiry_days)
    team_id = body.team_id if body.kind == "coach" else None
    inv = Invite(
        token=token,
        email=email_n,
        kind=body.kind,
        display_name=body.display_name,
        team_id=team_id,
        invited_by_person_id=admin.id,
        expires_at=exp,
    )
    session.add(inv)
    await session.commit()
    await session.refresh(inv)
    return inv
