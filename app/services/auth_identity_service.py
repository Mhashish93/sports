"""Resolve `/auth/me` identity from JWT + DB."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Athlete, Coach, Person
from app.schemas.auth_me import AuthMe
from app.services.auth_link import ensure_person_linked_to_jwt


def empty_auth_me() -> AuthMe:
    return AuthMe(
        person_id=None,
        email=None,
        name=None,
        auth_subject=None,
        is_platform_admin=False,
        coach_id=None,
        athlete_id=None,
    )


async def coach_athlete_ids(session: AsyncSession, person_id: int) -> tuple[int | None, int | None]:
    cr = await session.execute(select(Coach.id).where(Coach.person_id == person_id))
    coach_id = cr.scalar_one_or_none()
    ar = await session.execute(select(Athlete.id).where(Athlete.person_id == person_id))
    athlete_id = ar.scalar_one_or_none()
    return coach_id, athlete_id


async def auth_me_from_payload(session: AsyncSession, payload: dict) -> AuthMe:
    await ensure_person_linked_to_jwt(session, payload)

    sub = payload.get("sub")
    jwt_email = payload.get("email")
    if not sub or not isinstance(sub, str):
        return AuthMe(
            person_id=None,
            email=jwt_email if isinstance(jwt_email, str) else None,
            name=None,
            auth_subject=None,
            is_platform_admin=False,
            coach_id=None,
            athlete_id=None,
        )

    result = await session.execute(select(Person).where(Person.auth_subject == sub))
    person = result.scalar_one_or_none()
    if person is None:
        return AuthMe(
            person_id=None,
            email=jwt_email if isinstance(jwt_email, str) else None,
            name=None,
            auth_subject=sub,
            is_platform_admin=False,
            coach_id=None,
            athlete_id=None,
        )

    coach_id, athlete_id = await coach_athlete_ids(session, person.id)
    return AuthMe(
        person_id=person.id,
        email=person.email,
        name=person.name,
        auth_subject=person.auth_subject,
        is_platform_admin=person.is_platform_admin,
        coach_id=coach_id,
        athlete_id=athlete_id,
    )
