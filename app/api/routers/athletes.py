"""Athlete CRUD — HTTP layer only; see ``app.services.athletes_service``."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CoachRouteAccess, get_coach_route_access
from app.db.session import get_db
from app.schemas.athletes import AthleteCreate, AthleteRead, AthleteUpdate
from app.schemas.pagination import Paginated, page_params, PageParams
from app.services import athletes_service as athletes_svc

router = APIRouter()


@router.get("", response_model=Paginated[AthleteRead])
async def list_athletes(
    session: AsyncSession = Depends(get_db),
    _access: CoachRouteAccess = Depends(get_coach_route_access),
    p: PageParams = Depends(page_params),
) -> Paginated[AthleteRead]:
    return await athletes_svc.list_athletes(session, page=p.page, page_size=p.page_size)


@router.get("/{athlete_id}", response_model=AthleteRead)
async def get_athlete(
    athlete_id: int,
    session: AsyncSession = Depends(get_db),
    _access: CoachRouteAccess = Depends(get_coach_route_access),
) -> AthleteRead:
    return await athletes_svc.get_athlete(session, athlete_id)


@router.post("", response_model=AthleteRead, status_code=status.HTTP_201_CREATED)
async def create_athlete(
    body: AthleteCreate,
    session: AsyncSession = Depends(get_db),
    _access: CoachRouteAccess = Depends(get_coach_route_access),
) -> AthleteRead:
    return await athletes_svc.create_athlete(session, body)


@router.patch("/{athlete_id}", response_model=AthleteRead)
async def update_athlete(
    athlete_id: int,
    body: AthleteUpdate,
    session: AsyncSession = Depends(get_db),
    _access: CoachRouteAccess = Depends(get_coach_route_access),
) -> AthleteRead:
    return await athletes_svc.update_athlete(session, athlete_id, body)


@router.delete("/{athlete_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_athlete(
    athlete_id: int,
    session: AsyncSession = Depends(get_db),
    _access: CoachRouteAccess = Depends(get_coach_route_access),
) -> None:
    await athletes_svc.delete_athlete(session, athlete_id)
