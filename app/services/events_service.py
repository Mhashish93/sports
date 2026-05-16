"""Event CRUD + validation + athlete notifications."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CoachRouteAccess, RoutePrincipal, actor_coach_id_for_event_writes, coach_accessible_team_ids
from app.db.models import Athlete, AthleteTeam, CoachTeam, Event, Person, Team
from app.schemas.events import EventCreate, EventRead, EventUpdate
from app.schemas.pagination import Paginated
from app.services.email import send_email
from app.services.errors import ServiceError


async def validate_event_type_and_opponent(
    session: AsyncSession,
    *,
    home_team_id: int,
    event_type: str,
    opposing_team: str | None,
    accessible_team_ids: set[int] | None,
) -> None:
    if event_type == "practice":
        if opposing_team and str(opposing_team).strip():
            raise ServiceError(400, "Opposing team is only used for competition events.")
        return
    if not opposing_team or not str(opposing_team).strip():
        raise ServiceError(400, "Competition events require an opposing team from the list.")
    name = str(opposing_team).strip()
    r = await session.execute(select(Team).where(Team.name == name))
    opp = r.scalar_one_or_none()
    if opp is None or opp.id == home_team_id:
        raise ServiceError(400, "Choose a valid opposing team (another team from the list).")
    if accessible_team_ids is not None:
        if home_team_id not in accessible_team_ids:
            raise ServiceError(400, "Coach is not assigned to this team")
        if opp.id not in accessible_team_ids:
            raise ServiceError(400, "Opposing team must be one of your teams.")


async def athlete_emails_for_team(session: AsyncSession, team_id: int) -> list[str]:
    q = (
        select(Person.email)
        .join(Athlete, Athlete.person_id == Person.id)
        .join(AthleteTeam, AthleteTeam.athlete_id == Athlete.id)
        .where(AthleteTeam.team_id == team_id)
    )
    r = await session.execute(q)
    return [row[0] for row in r.all() if row[0]]


async def notify_players_new_event(session: AsyncSession, *, team_id: int, event: Event) -> None:
    recipients = await athlete_emails_for_team(session, team_id)
    subject = f"New {event.event_type}: {event.location}"
    body = (
        f"A new event was scheduled for your team.\n\n"
        f"Type: {event.event_type}\n"
        f"When: {event.starts_at.isoformat()}\n"
        f"Location: {event.location}\n"
    )
    if event.description:
        body += f"\nDetails: {event.description}\n"
    if event.opposing_team:
        body += f"\nOpponent: {event.opposing_team}\n"
    await send_email(to_addrs=recipients, subject=subject, body=body)


async def event_reader_team_ids(session: AsyncSession, principal: RoutePrincipal) -> set[int] | None:
    """``None`` = all teams (platform admin). Otherwise scoped team ids."""
    if principal.person.is_platform_admin:
        return None
    if principal.coach is not None:
        r = await session.execute(select(CoachTeam.team_id).where(CoachTeam.coach_id == principal.coach.id))
        return {row[0] for row in r.all()}
    if principal.athlete is not None:
        r = await session.execute(select(AthleteTeam.team_id).where(AthleteTeam.athlete_id == principal.athlete.id))
        return {row[0] for row in r.all()}
    raise AssertionError("require_event_reader should guarantee coach or athlete or admin")


def _event_row_to_read(event: Event, team_name: str) -> EventRead:
    return EventRead(
        id=event.id,
        team_id=event.team_id,
        team_name=team_name,
        event_type=event.event_type,  # type: ignore[arg-type]
        starts_at=event.starts_at,
        location=event.location,
        description=event.description,
        opposing_team=event.opposing_team,
        created_by_coach_id=event.created_by_coach_id,
        created_at=event.created_at,
        idempotency_key=event.idempotency_key,
    )


async def event_to_read(session: AsyncSession, event: Event) -> EventRead:
    tn = await session.scalar(select(Team.name).where(Team.id == event.team_id))
    return _event_row_to_read(event, str(tn or ""))


async def list_events(
    session: AsyncSession, principal: RoutePrincipal, *, page: int, page_size: int
) -> Paginated[EventRead]:
    team_ids = await event_reader_team_ids(session, principal)
    count_q = select(func.count()).select_from(Event)
    if team_ids is not None:
        if not team_ids:
            return Paginated(items=[], total=0, page=page, page_size=page_size)
        count_q = count_q.where(Event.team_id.in_(team_ids))
    total = int((await session.execute(count_q)).scalar_one() or 0)
    offset = (page - 1) * page_size
    q = (
        select(Event, Team.name)
        .join(Team, Event.team_id == Team.id)
        .order_by(Event.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    if team_ids is not None:
        q = q.where(Event.team_id.in_(team_ids))
    rows = (await session.execute(q)).all()
    items = [_event_row_to_read(e, str(tn)) for e, tn in rows]
    return Paginated(items=items, total=total, page=page, page_size=page_size)


async def get_event(session: AsyncSession, principal: RoutePrincipal, event_id: int) -> EventRead:
    team_ids = await event_reader_team_ids(session, principal)
    q = select(Event, Team.name).join(Team, Event.team_id == Team.id).where(Event.id == event_id)
    if team_ids is not None:
        q = q.where(Event.team_id.in_(team_ids))
    row = (await session.execute(q)).one_or_none()
    if row is None:
        raise ServiceError(404, "Event not found")
    e, tn = row
    return _event_row_to_read(e, str(tn))


async def _get_event_entity_for_write(session: AsyncSession, access: CoachRouteAccess, event_id: int) -> Event:
    team_ids = await coach_accessible_team_ids(session, access)
    q = select(Event).where(Event.id == event_id)
    if team_ids is not None:
        q = q.where(Event.team_id.in_(team_ids))
    r = await session.execute(q)
    event = r.scalar_one_or_none()
    if event is None:
        raise ServiceError(404, "Event not found")
    return event


async def create_event(session: AsyncSession, access: CoachRouteAccess, body: EventCreate) -> EventRead:
    team_ids = await coach_accessible_team_ids(session, access)
    if team_ids is not None and body.team_id not in team_ids:
        raise ServiceError(400, "Coach is not assigned to this team")
    await validate_event_type_and_opponent(
        session,
        home_team_id=body.team_id,
        event_type=body.event_type,
        opposing_team=body.opposing_team,
        accessible_team_ids=team_ids,
    )
    created_by = await actor_coach_id_for_event_writes(session, access)
    event = Event(
        team_id=body.team_id,
        event_type=body.event_type,
        starts_at=body.starts_at,
        location=body.location,
        description=body.description,
        opposing_team=body.opposing_team,
        created_by_coach_id=created_by,
        idempotency_key=body.idempotency_key,
    )
    session.add(event)
    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        raise ServiceError(409, "Duplicate idempotency_key") from e
    await session.refresh(event)
    await notify_players_new_event(session, team_id=body.team_id, event=event)
    return await event_to_read(session, event)


async def update_event(session: AsyncSession, access: CoachRouteAccess, event_id: int, body: EventUpdate) -> EventRead:
    team_ids = await coach_accessible_team_ids(session, access)
    event = await _get_event_entity_for_write(session, access, event_id)
    data = body.model_dump(exclude_unset=True)
    new_team_id = data.get("team_id", event.team_id)
    new_type = data.get("event_type", event.event_type)
    new_opposing = data["opposing_team"] if "opposing_team" in data else event.opposing_team
    if team_ids is not None and new_team_id not in team_ids:
        raise ServiceError(400, "Coach is not assigned to target team")
    await validate_event_type_and_opponent(
        session,
        home_team_id=new_team_id,
        event_type=new_type,
        opposing_team=new_opposing,
        accessible_team_ids=team_ids,
    )
    for k, v in data.items():
        setattr(event, k, v)
    await session.commit()
    await session.refresh(event)
    return await event_to_read(session, event)


async def delete_event(session: AsyncSession, access: CoachRouteAccess, event_id: int) -> None:
    event = await _get_event_entity_for_write(session, access, event_id)
    await session.delete(event)
    await session.commit()
