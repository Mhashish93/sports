"""Voice memo routes — uploads assembled in ``app.services.voice_jobs_service``."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_coach
from app.db.models import Coach, VoiceJob
from app.db.session import get_db
from app.schemas.pagination import Paginated, page_params, PageParams
from app.schemas.voice_jobs import VoiceJobRead
from app.services import voice_jobs_service as voice_svc

router = APIRouter()


@router.post("", response_model=VoiceJobRead, status_code=status.HTTP_201_CREATED)
async def create_voice_job(
    session: AsyncSession = Depends(get_db),
    coach: Coach = Depends(get_current_coach),
    file: UploadFile = File(...),
) -> VoiceJob:
    raw = await file.read()
    return await voice_svc.create_voice_job(session, coach, content_type=file.content_type, raw=raw)


@router.get("", response_model=Paginated[VoiceJobRead])
async def list_voice_jobs(
    session: AsyncSession = Depends(get_db),
    coach: Coach = Depends(get_current_coach),
    p: PageParams = Depends(page_params),
) -> Paginated[VoiceJobRead]:
    return await voice_svc.list_voice_jobs(session, coach, page=p.page, page_size=p.page_size)


@router.post("/{job_id}/retry", response_model=VoiceJobRead)
async def retry_voice_job_route(
    job_id: int,
    session: AsyncSession = Depends(get_db),
    coach: Coach = Depends(get_current_coach),
) -> VoiceJob:
    return await voice_svc.retry_voice_job(session, coach, job_id)


@router.get("/{job_id}", response_model=VoiceJobRead)
async def get_voice_job(
    job_id: int,
    session: AsyncSession = Depends(get_db),
    coach: Coach = Depends(get_current_coach),
) -> VoiceJob:
    return await voice_svc.get_voice_job(session, coach, job_id)
