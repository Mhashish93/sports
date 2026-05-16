"""Team CRUD — HTTP layer only; see ``app.services.teams_service``."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CoachRouteAccess, get_coach_route_access
from app.db.models import Team
from app.db.session import get_db
from app.schemas.teams import TeamCreate, TeamRead, TeamUpdate
from app.services import teams_service as teams_svc

router = APIRouter()


@router.get("", response_model=list[TeamRead])
async def list_teams(
    session: AsyncSession = Depends(get_db),
    access: CoachRouteAccess = Depends(get_coach_route_access),
) -> list[Team]:
    return await teams_svc.list_teams(session, access)


@router.get("/{team_id}", response_model=TeamRead)
async def get_team(
    team_id: int,
    session: AsyncSession = Depends(get_db),
    access: CoachRouteAccess = Depends(get_coach_route_access),
) -> Team:
    return await teams_svc.get_team(session, access, team_id)


@router.post("", response_model=TeamRead, status_code=status.HTTP_201_CREATED)
async def create_team(
    body: TeamCreate,
    session: AsyncSession = Depends(get_db),
    access: CoachRouteAccess = Depends(get_coach_route_access),
) -> Team:
    return await teams_svc.create_team(session, access, body)


@router.patch("/{team_id}", response_model=TeamRead)
async def update_team(
    team_id: int,
    body: TeamUpdate,
    session: AsyncSession = Depends(get_db),
    access: CoachRouteAccess = Depends(get_coach_route_access),
) -> Team:
    return await teams_svc.update_team(session, access, team_id, body)


@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_team(
    team_id: int,
    session: AsyncSession = Depends(get_db),
    access: CoachRouteAccess = Depends(get_coach_route_access),
) -> None:
    await teams_svc.delete_team(session, access, team_id)
