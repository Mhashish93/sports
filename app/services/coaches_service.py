"""Coach directory, admin CRUD, athlete invites."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import CoachRouteAccess
from app.core.config import get_settings
from app.db.models import Athlete, Coach, CoachTeam, Event, Invite, Person, Team
from app.schemas.coaches import CoachCreate, CoachMe, CoachUpdate
from app.schemas.invites import CoachAthleteInviteCreate
from app.schemas.pagination import Paginated
from app.services.errors import ServiceError


async def team_ids_for_coach(session: AsyncSession, coach_id: int) -> list[int]:
    r = await session.execute(
        select(CoachTeam.team_id).where(CoachTeam.coach_id == coach_id).order_by(CoachTeam.team_id)
    )
    return [row[0] for row in r.all()]


async def coach_to_me(session: AsyncSession, coach: Coach) -> CoachMe:
    await session.refresh(coach, attribute_names=["person"])
    tids = await team_ids_for_coach(session, coach.id)
    p = coach.person
    return CoachMe(
        id=coach.id,
        person_id=coach.person_id,
        name=p.name,
        email=p.email,
        auth_subject=p.auth_subject,
        notes=coach.notes,
        payment_tier=coach.payment_tier,
        subscription_id=coach.subscription_id,
        team_ids=tids,
    )


async def coach_team_ids(session: AsyncSession, coach: Coach) -> set[int]:
    r = await session.execute(select(CoachTeam.team_id).where(CoachTeam.coach_id == coach.id))
    return {row[0] for row in r.all()}


async def get_coach_me(session: AsyncSession, coach: Coach) -> CoachMe:
    return await coach_to_me(session, coach)


async def list_coaches(session: AsyncSession, *, page: int, page_size: int) -> Paginated[CoachMe]:
    total = int((await session.execute(select(func.count()).select_from(Coach))).scalar_one() or 0)
    offset = (page - 1) * page_size
    r = await session.execute(
        select(Coach).options(selectinload(Coach.person)).order_by(Coach.id).offset(offset).limit(page_size)
    )
    items: list[CoachMe] = []
    for c in r.scalars().unique().all():
        items.append(await coach_to_me(session, c))
    return Paginated(items=items, total=total, page=page, page_size=page_size)


async def _ensure_team_links(session: AsyncSession, coach_id: int, team_ids: list[int]) -> None:
    seen: set[int] = set()
    for tid in team_ids:
        if tid in seen:
            continue
        seen.add(tid)
        tr = await session.scalar(select(Team.id).where(Team.id == tid))
        if tr is None:
            raise ServiceError(400, f"Team {tid} not found")
        session.add(CoachTeam(coach_id=coach_id, team_id=tid))


async def create_coach(session: AsyncSession, body: CoachCreate) -> CoachMe:
    email_n = str(body.email).lower().strip()
    existing = await session.execute(select(Person).where(Person.email == email_n))
    if existing.scalar_one_or_none() is not None:
        raise ServiceError(
            409,
            "A person with this email already exists. Use a coach invite or another email.",
        )
    person = Person(name=body.name.strip(), email=email_n)
    session.add(person)
    await session.flush()
    coach = Coach(
        person_id=person.id,
        notes=body.notes,
        payment_tier=body.payment_tier.value if body.payment_tier is not None else None,
        subscription_id=None,
    )
    session.add(coach)
    await session.flush()
    await _ensure_team_links(session, coach.id, body.team_ids)
    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        raise ServiceError(409, "Could not create coach (duplicate or invalid data).") from e
    await session.refresh(coach, attribute_names=["person"])
    return await coach_to_me(session, coach)


async def update_coach(session: AsyncSession, coach_id: int, body: CoachUpdate) -> CoachMe:
    r = await session.execute(select(Coach).options(selectinload(Coach.person)).where(Coach.id == coach_id))
    coach = r.scalar_one_or_none()
    if coach is None:
        raise ServiceError(404, "Coach not found")
    data = body.model_dump(exclude_unset=True)
    if "name" in data:
        coach.person.name = data["name"]
    if "notes" in data:
        coach.notes = data["notes"]
    if "payment_tier" in data:
        pt = data["payment_tier"]
        coach.payment_tier = pt.value if pt is not None else None
    if "team_ids" in data and data["team_ids"] is not None:
        await session.execute(delete(CoachTeam).where(CoachTeam.coach_id == coach_id))
        await _ensure_team_links(session, coach_id, data["team_ids"])
    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        raise ServiceError(409, "Could not update coach (invalid data).") from e
    await session.refresh(coach, attribute_names=["person"])
    return await coach_to_me(session, coach)


async def delete_coach(session: AsyncSession, coach_id: int) -> None:
    r = await session.execute(select(Coach).options(selectinload(Coach.person)).where(Coach.id == coach_id))
    coach = r.scalar_one_or_none()
    if coach is None:
        raise ServiceError(404, "Coach not found")
    person = coach.person
    if person.is_platform_admin:
        raise ServiceError(400, "Cannot delete a coach linked to a platform admin account.")
    person_id = person.id
    await session.execute(delete(Event).where(Event.created_by_coach_id == coach_id))
    await session.delete(coach)
    await session.flush()
    ath = await session.execute(select(Athlete.id).where(Athlete.person_id == person_id))
    if ath.scalar_one_or_none() is None:
        p_row = await session.get(Person, person_id)
        if p_row is not None:
            await session.delete(p_row)
    await session.commit()


async def create_athlete_invite(session: AsyncSession, access: CoachRouteAccess, body: CoachAthleteInviteCreate) -> Invite:
    settings = get_settings()
    if access.all_team_scope:
        tr = await session.execute(select(Team.id).where(Team.id == body.team_id))
        if tr.scalar_one_or_none() is None:
            raise ServiceError(400, "Team not found")
    else:
        if access.coach is None:
            raise ServiceError(403, "No coach profile for this user.")
        team_ids = await coach_team_ids(session, access.coach)
        if body.team_id not in team_ids:
            raise ServiceError(400, "Coach is not assigned to this team")
    inviter_person_id = access.coach.person_id if access.coach is not None else access.person.id
    email_n = str(body.email).lower().strip()
    token = str(uuid.uuid4())
    exp = datetime.now(timezone.utc) + timedelta(days=settings.invite_expiry_days)
    inv = Invite(
        token=token,
        email=email_n,
        kind="athlete",
        display_name=body.display_name,
        team_id=body.team_id,
        invited_by_person_id=inviter_person_id,
        expires_at=exp,
    )
    session.add(inv)
    await session.commit()
    await session.refresh(inv)
    return inv
