"""Athlete CRUD."""

from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Athlete, AthleteTeam, Person
from app.schemas.athletes import AthleteCreate, AthleteRead, AthleteUpdate
from app.schemas.pagination import Paginated
from app.services.errors import ServiceError


async def athlete_read(session: AsyncSession, athlete: Athlete) -> AthleteRead:
    await session.refresh(athlete, attribute_names=["person"])
    r = await session.execute(select(AthleteTeam.team_id).where(AthleteTeam.athlete_id == athlete.id))
    team_ids = [row[0] for row in r.all()]
    p = athlete.person
    return AthleteRead(
        id=athlete.id,
        person_id=athlete.person_id,
        name=p.name,
        email=p.email,
        position=athlete.position,
        team_ids=team_ids,
    )


async def list_athletes(session: AsyncSession, *, page: int, page_size: int) -> Paginated[AthleteRead]:
    total = int((await session.execute(select(func.count()).select_from(Athlete))).scalar_one() or 0)
    offset = (page - 1) * page_size
    r = await session.execute(
        select(Athlete).options(selectinload(Athlete.person)).order_by(Athlete.id).offset(offset).limit(page_size)
    )
    items: list[AthleteRead] = []
    for a in r.scalars().unique().all():
        items.append(await athlete_read(session, a))
    return Paginated(items=items, total=total, page=page, page_size=page_size)


async def get_athlete(session: AsyncSession, athlete_id: int) -> AthleteRead:
    r = await session.execute(
        select(Athlete).options(selectinload(Athlete.person)).where(Athlete.id == athlete_id)
    )
    athlete = r.scalar_one_or_none()
    if athlete is None:
        raise ServiceError(404, "Athlete not found")
    return await athlete_read(session, athlete)


async def create_athlete(session: AsyncSession, body: AthleteCreate) -> AthleteRead:
    person = Person(name=body.name, email=str(body.email))
    session.add(person)
    await session.flush()
    athlete = Athlete(person_id=person.id, position=body.position)
    session.add(athlete)
    await session.flush()
    for tid in body.team_ids:
        session.add(AthleteTeam(athlete_id=athlete.id, team_id=tid))
    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        raise ServiceError(409, "Duplicate email or invalid team id") from e
    await session.refresh(athlete)
    return await athlete_read(session, athlete)


async def update_athlete(session: AsyncSession, athlete_id: int, body: AthleteUpdate) -> AthleteRead:
    r = await session.execute(
        select(Athlete).options(selectinload(Athlete.person)).where(Athlete.id == athlete_id)
    )
    athlete = r.scalar_one_or_none()
    if athlete is None:
        raise ServiceError(404, "Athlete not found")
    if body.name is not None:
        athlete.person.name = body.name
    if body.email is not None:
        athlete.person.email = str(body.email)
    if body.position is not None:
        athlete.position = body.position
    if body.team_ids is not None:
        await session.execute(delete(AthleteTeam).where(AthleteTeam.athlete_id == athlete_id))
        for tid in body.team_ids:
            session.add(AthleteTeam(athlete_id=athlete.id, team_id=tid))
    await session.commit()
    await session.refresh(athlete)
    return await athlete_read(session, athlete)


async def delete_athlete(session: AsyncSession, athlete_id: int) -> None:
    r = await session.execute(select(Athlete).where(Athlete.id == athlete_id))
    athlete = r.scalar_one_or_none()
    if athlete is None:
        raise ServiceError(404, "Athlete not found")
    person_id = athlete.person_id
    await session.execute(delete(AthleteTeam).where(AthleteTeam.athlete_id == athlete_id))
    await session.execute(delete(Athlete).where(Athlete.id == athlete_id))
    await session.execute(delete(Person).where(Person.id == person_id))
    await session.commit()
