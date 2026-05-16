"""Event CRUD — HTTP layer only; see ``app.services.events_service``."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CoachRouteAccess, RoutePrincipal, get_coach_route_access, require_event_reader
from app.db.session import get_db
from app.schemas.events import EventCreate, EventRead, EventUpdate
from app.schemas.pagination import Paginated, page_params, PageParams
from app.services import events_service as events_svc

router = APIRouter()


@router.get("", response_model=Paginated[EventRead])
async def list_events(
    session: AsyncSession = Depends(get_db),
    principal: RoutePrincipal = Depends(require_event_reader),
    p: PageParams = Depends(page_params),
) -> Paginated[EventRead]:
    return await events_svc.list_events(session, principal, page=p.page, page_size=p.page_size)


@router.get("/{event_id}", response_model=EventRead)
async def get_event(
    event_id: int,
    session: AsyncSession = Depends(get_db),
    principal: RoutePrincipal = Depends(require_event_reader),
) -> EventRead:
    return await events_svc.get_event(session, principal, event_id)


@router.post("", response_model=EventRead, status_code=status.HTTP_201_CREATED)
async def create_event(
    body: EventCreate,
    session: AsyncSession = Depends(get_db),
    access: CoachRouteAccess = Depends(get_coach_route_access),
) -> EventRead:
    return await events_svc.create_event(session, access, body)


@router.patch("/{event_id}", response_model=EventRead)
async def update_event(
    event_id: int,
    body: EventUpdate,
    session: AsyncSession = Depends(get_db),
    access: CoachRouteAccess = Depends(get_coach_route_access),
) -> EventRead:
    return await events_svc.update_event(session, access, event_id, body)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(
    event_id: int,
    session: AsyncSession = Depends(get_db),
    access: CoachRouteAccess = Depends(get_coach_route_access),
) -> None:
    await events_svc.delete_event(session, access, event_id)
