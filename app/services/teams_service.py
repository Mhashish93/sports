"""Team CRUD."""

from __future__ import annotations

from enum import Enum

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CoachRouteAccess, coach_accessible_team_ids
from app.db.models import CoachTeam, Team
from app.schemas.teams import TeamCreate, TeamUpdate
from app.services.errors import ServiceError


async def list_teams(session: AsyncSession, access: CoachRouteAccess) -> list[Team]:
    team_ids = await coach_accessible_team_ids(session, access)
    if team_ids is not None and not team_ids:
        return []
    if team_ids is None:
        r = await session.execute(select(Team).order_by(Team.name))
    else:
        r = await session.execute(select(Team).where(Team.id.in_(team_ids)).order_by(Team.name))
    return list(r.scalars().all())


async def get_team(session: AsyncSession, access: CoachRouteAccess, team_id: int) -> Team:
    team_ids = await coach_accessible_team_ids(session, access)
    if team_ids is not None and team_id not in team_ids:
        raise ServiceError(404, "Team not found")
    r = await session.execute(select(Team).where(Team.id == team_id))
    team = r.scalar_one_or_none()
    if team is None:
        raise ServiceError(404, "Team not found")
    return team


async def create_team(session: AsyncSession, access: CoachRouteAccess, body: TeamCreate) -> Team:
    team = Team(name=body.name, league=body.league.value, sport=body.sport.value)
    session.add(team)
    await session.flush()
    if access.coach is not None:
        session.add(CoachTeam(coach_id=access.coach.id, team_id=team.id))
    await session.commit()
    await session.refresh(team)
    return team


async def update_team(session: AsyncSession, access: CoachRouteAccess, team_id: int, body: TeamUpdate) -> Team:
    team_ids = await coach_accessible_team_ids(session, access)
    if team_ids is not None and team_id not in team_ids:
        raise ServiceError(404, "Team not found")
    r = await session.execute(select(Team).where(Team.id == team_id))
    team = r.scalar_one_or_none()
    if team is None:
        raise ServiceError(404, "Team not found")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        if isinstance(v, Enum):
            v = v.value
        setattr(team, k, v)
    await session.commit()
    await session.refresh(team)
    return team


async def delete_team(session: AsyncSession, access: CoachRouteAccess, team_id: int) -> None:
    team_ids = await coach_accessible_team_ids(session, access)
    if team_ids is not None and team_id not in team_ids:
        raise ServiceError(404, "Team not found")
    await session.execute(delete(Team).where(Team.id == team_id))
    await session.commit()
