"""Invite redemption (JWT email must match invite)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Athlete, AthleteTeam, Coach, CoachTeam, Invite, Person, Team
from app.schemas.auth_me import AuthMe
from app.services.errors import ServiceError


async def redeem_invite(session: AsyncSession, *, token: str, sub: str, jwt_email_n: str) -> AuthMe:
    r = await session.execute(select(Invite).where(Invite.token == token))
    invite = r.scalar_one_or_none()
    if invite is None:
        raise ServiceError(404, "Invite not found")
    if invite.consumed_at is not None:
        if invite.consumed_by_sub == sub:
            return await auth_me_from_sub(session, sub)
        raise ServiceError(400, "This invite was already used")

    if invite.expires_at < datetime.now(timezone.utc):
        raise ServiceError(400, "Invite expired")

    if invite.email.lower().strip() != jwt_email_n:
        raise ServiceError(
            400,
            "Signed-in email does not match the invite. Sign in with the invited email.",
        )

    person = await _resolve_or_create_person(session, invite, sub, jwt_email_n)
    await _apply_invite_kind(session, invite, person)
    invite.consumed_at = datetime.now(timezone.utc)
    invite.consumed_by_sub = sub
    await session.commit()
    await session.refresh(person)
    return await build_auth_me(session, person)


async def _resolve_or_create_person(session: AsyncSession, invite: Invite, sub: str, jwt_email_n: str) -> Person:
    r = await session.execute(select(Person).where(Person.email == invite.email))
    person = r.scalar_one_or_none()
    if person is None:
        name = invite.display_name or invite.email.split("@", 1)[0]
        person = Person(
            email=invite.email,
            name=name,
            auth_subject=sub,
            is_platform_admin=invite.kind == "admin",
        )
        session.add(person)
        await session.flush()
        return person

    if person.auth_subject and person.auth_subject != sub:
        raise ServiceError(409, "This email is already linked to another Supabase account.")
    person.auth_subject = sub
    if invite.kind == "admin":
        person.is_platform_admin = True
    if invite.display_name:
        person.name = invite.display_name
    await session.flush()
    return person


async def _apply_invite_kind(session: AsyncSession, invite: Invite, person: Person) -> None:
    if invite.kind == "admin":
        person.is_platform_admin = True
        await session.flush()
        return
    if invite.kind == "coach":
        r = await session.execute(select(Coach).where(Coach.person_id == person.id))
        coach = r.scalar_one_or_none()
        if coach is None:
            coach = Coach(person_id=person.id, notes=None, payment_tier="basic", subscription_id=None)
            session.add(coach)
            await session.flush()
        if invite.team_id is not None:
            tid = await session.scalar(select(Team.id).where(Team.id == invite.team_id))
            if tid is None:
                raise ServiceError(400, "Invite references an unknown team")
            lk = await session.execute(
                select(CoachTeam).where(CoachTeam.coach_id == coach.id, CoachTeam.team_id == invite.team_id)
            )
            if lk.scalar_one_or_none() is None:
                session.add(CoachTeam(coach_id=coach.id, team_id=invite.team_id))
        await session.flush()
        return
    if invite.kind == "athlete":
        if invite.team_id is None:
            raise ServiceError(500, "Athlete invite missing team_id")
        ar = await session.execute(select(Athlete).where(Athlete.person_id == person.id))
        athlete = ar.scalar_one_or_none()
        if athlete is None:
            athlete = Athlete(person_id=person.id, position=None)
            session.add(athlete)
            await session.flush()
        tr = await session.execute(
            select(AthleteTeam).where(
                AthleteTeam.athlete_id == athlete.id,
                AthleteTeam.team_id == invite.team_id,
            )
        )
        if tr.scalar_one_or_none() is None:
            session.add(AthleteTeam(athlete_id=athlete.id, team_id=invite.team_id))
        await session.flush()
        return
    raise ServiceError(500, "Unknown invite kind")


async def build_auth_me(session: AsyncSession, person: Person) -> AuthMe:
    cid = (await session.execute(select(Coach.id).where(Coach.person_id == person.id))).scalar_one_or_none()
    aid = (await session.execute(select(Athlete.id).where(Athlete.person_id == person.id))).scalar_one_or_none()
    return AuthMe(
        person_id=person.id,
        email=person.email,
        name=person.name,
        auth_subject=person.auth_subject,
        is_platform_admin=person.is_platform_admin,
        coach_id=cid,
        athlete_id=aid,
    )


async def auth_me_from_sub(session: AsyncSession, sub: str) -> AuthMe:
    r = await session.execute(select(Person).where(Person.auth_subject == sub))
    person = r.scalar_one_or_none()
    if person is None:
        raise ServiceError(404, "Person not found")
    return await build_auth_me(session, person)
