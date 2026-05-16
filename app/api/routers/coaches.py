"""Coach HTTP routes — logic in ``app.services.coaches_service``."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CoachRouteAccess, get_coach_route_access, get_current_coach, require_platform_admin
from app.db.models import Coach, Invite, Person
from app.db.session import get_db
from app.schemas.coaches import CoachCreate, CoachMe, CoachUpdate
from app.schemas.pagination import Paginated, page_params, PageParams
from app.schemas.invites import CoachAthleteInviteCreate, InviteRead
from app.services import coaches_service as coaches_svc

router = APIRouter()


@router.get("/me", response_model=CoachMe)
async def coach_me(
    coach: Coach = Depends(get_current_coach),
    session: AsyncSession = Depends(get_db),
) -> CoachMe:
    return await coaches_svc.get_coach_me(session, coach)


@router.get("", response_model=Paginated[CoachMe])
async def list_coaches(
    session: AsyncSession = Depends(get_db),
    _admin: Person = Depends(require_platform_admin),
    p: PageParams = Depends(page_params),
) -> Paginated[CoachMe]:
    return await coaches_svc.list_coaches(session, page=p.page, page_size=p.page_size)


@router.post("", response_model=CoachMe, status_code=status.HTTP_201_CREATED)
async def create_coach(
    body: CoachCreate,
    session: AsyncSession = Depends(get_db),
    _admin: Person = Depends(require_platform_admin),
) -> CoachMe:
    return await coaches_svc.create_coach(session, body)


@router.patch("/{coach_id}", response_model=CoachMe)
async def update_coach(
    coach_id: int,
    body: CoachUpdate,
    session: AsyncSession = Depends(get_db),
    _admin: Person = Depends(require_platform_admin),
) -> CoachMe:
    return await coaches_svc.update_coach(session, coach_id, body)


@router.delete("/{coach_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_coach(
    coach_id: int,
    session: AsyncSession = Depends(get_db),
    _admin: Person = Depends(require_platform_admin),
) -> None:
    await coaches_svc.delete_coach(session, coach_id)


@router.post("/invites/athlete", response_model=InviteRead, status_code=status.HTTP_201_CREATED)
async def invite_athlete(
    body: CoachAthleteInviteCreate,
    session: AsyncSession = Depends(get_db),
    access: CoachRouteAccess = Depends(get_coach_route_access),
) -> Invite:
    return await coaches_svc.create_athlete_invite(session, access, body)
