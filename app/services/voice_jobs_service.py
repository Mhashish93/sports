"""Voice memo uploads + persistence (local disk or S3; optional Redis enqueue Plan C)."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path, PurePosixPath

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings, voice_storage_path
from app.db.models import Coach, CoachTeam, Team, VoiceJob
from app.schemas.pagination import Paginated
from app.schemas.voice_jobs import VoiceJobRead
from app.services import queue as queue_svc
from app.services import voice_blob_storage as blob
from app.services.errors import ServiceError

_ERR_MAX = 4000


def _trunc(msg: str | None, *, max_len: int = _ERR_MAX) -> str | None:
    if msg is None:
        return None
    s = str(msg).strip()
    if len(s) <= max_len:
        return s
    return s[: max_len - 3] + "..."


async def _coach_team_names(session: AsyncSession, coach_id: int) -> list[str]:
    tr = await session.execute(
        select(Team.name)
        .join(CoachTeam, CoachTeam.team_id == Team.id)
        .where(CoachTeam.coach_id == coach_id)
        .order_by(Team.name)
    )
    return [row[0] for row in tr.all()]


def external_job_id_from_object_key(object_key: str) -> str:
    """UUID string embedded in ``coach_id/uuid.ext`` object keys."""
    name = PurePosixPath(object_key.replace("\\", "/")).name
    if "." in name:
        return name.rsplit(".", 1)[0]
    return name


def mime_ok(content_type: str | None) -> bool:
    if not content_type:
        return False
    base = content_type.split(";")[0].strip().lower()
    if base in ("application/octet-stream",):
        return True
    if base == "video/webm":
        return True
    return base.startswith("audio/")


def suffix_for_mime(content_type: str) -> str:
    base = content_type.split(";")[0].strip().lower()
    if "wav" in base:
        return ".wav"
    if "mpeg" in base or "mp3" in base:
        return ".mp3"
    return ".webm"


def write_file(abs_path: Path, data: bytes) -> None:
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_bytes(data)


async def create_voice_job(session: AsyncSession, coach: Coach, *, content_type: str | None, raw: bytes) -> VoiceJob:
    settings = get_settings()
    if not mime_ok(content_type):
        raise ServiceError(
            400,
            "Upload an audio file (e.g. audio/webm) or video/webm from MediaRecorder.",
        )
    if len(raw) > settings.voice_max_upload_bytes:
        raise ServiceError(
            413,
            f"File too large (max {settings.voice_max_upload_bytes} bytes).",
        )
    if not raw:
        raise ServiceError(400, "Empty file.")

    ext = suffix_for_mime(content_type or "audio/webm")
    job_uid = str(uuid.uuid4())
    rel_key = PurePosixPath(str(coach.id)) / f"{job_uid}{ext}"
    object_key_str = str(rel_key).replace("\\", "/")

    configured = settings.voice_s3_bucket.strip()
    uses = settings.voice_uses_s3

    if uses:
        bucket = configured
        ct = (content_type or "audio/webm").split(";")[0].strip() or "application/octet-stream"
        await asyncio.to_thread(
            blob.put_voice_object,
            settings,
            bucket=bucket,
            object_key=object_key_str,
            data=raw,
            content_type=ct,
        )
    else:
        root = voice_storage_path()
        abs_path = root / str(coach.id) / f"{job_uid}{ext}"
        await asyncio.to_thread(write_file, abs_path, raw)
        bucket = blob.LOCAL_BUCKET

    job = VoiceJob(
        coach_id=coach.id,
        bucket=bucket,
        object_key=object_key_str,
        status="pending",
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)

    tr = await _coach_team_names(session, coach.id)

    payload = {
        "schema_version": 1,
        "job_id": job_uid,
        "bucket": job.bucket,
        "object_key": job.object_key,
        "coach_id": coach.id,
        "team_names": tr,
    }
    enqueued = await asyncio.to_thread(queue_svc.enqueue_ai_input, payload)
    if enqueued:
        await session.execute(
            update(VoiceJob).where(VoiceJob.id == job.id).values(status="queued", last_error=None)
        )
        await session.commit()
        await session.refresh(job)
    else:
        note = _trunc(
            "File saved; AI queue is not configured (set REDIS_URL) or enqueue failed — job stays pending."
        )
        await session.execute(update(VoiceJob).where(VoiceJob.id == job.id).values(last_error=note))
        await session.commit()
        await session.refresh(job)

    return job


async def list_voice_jobs(
    session: AsyncSession, coach: Coach, *, page: int, page_size: int
) -> Paginated[VoiceJobRead]:
    total = int(
        (
            await session.execute(
                select(func.count()).select_from(VoiceJob).where(VoiceJob.coach_id == coach.id)
            )
        ).scalar_one()
        or 0
    )
    offset = (page - 1) * page_size
    r = await session.execute(
        select(VoiceJob)
        .where(VoiceJob.coach_id == coach.id)
        .order_by(VoiceJob.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    jobs = list(r.scalars().all())
    items = [VoiceJobRead.model_validate(j) for j in jobs]
    return Paginated(items=items, total=total, page=page, page_size=page_size)


async def get_voice_job(session: AsyncSession, coach: Coach, job_id: int) -> VoiceJob:
    r = await session.execute(
        select(VoiceJob).where(VoiceJob.id == job_id, VoiceJob.coach_id == coach.id)
    )
    job = r.scalar_one_or_none()
    if job is None:
        raise ServiceError(404, "Voice job not found")
    return job


_RETRYABLE = frozenset({"pending", "queued", "failed"})


async def retry_voice_job(session: AsyncSession, coach: Coach, job_id: int) -> VoiceJob:
    """Re-``XADD`` the same blob to ``ai:input`` for pending / queued / failed jobs."""
    job = await get_voice_job(session, coach, job_id)
    if job.status == "completed":
        raise ServiceError(400, "Completed voice jobs cannot be retried.")
    if job.status not in _RETRYABLE:
        raise ServiceError(400, f"Cannot retry a job in status {job.status!r}.")

    exists = await asyncio.to_thread(
        lambda: blob.voice_object_exists(get_settings(), bucket=job.bucket, object_key=job.object_key),
    )
    if not exists:
        raise ServiceError(400, "Voice file is missing (local disk or S3); upload a new memo instead.")

    job_uid = external_job_id_from_object_key(job.object_key)
    team_names = await _coach_team_names(session, coach.id)
    payload = {
        "schema_version": 1,
        "job_id": job_uid,
        "bucket": job.bucket,
        "object_key": job.object_key,
        "coach_id": coach.id,
        "team_names": team_names,
    }
    enqueued = await asyncio.to_thread(queue_svc.enqueue_ai_input, payload)
    if enqueued:
        await session.execute(
            update(VoiceJob).where(VoiceJob.id == job.id).values(status="queued", last_error=None)
        )
        await session.commit()
        await session.refresh(job)
        return job

    note = _trunc("Retry failed: Redis is not configured or XADD failed (check REDIS_URL).")
    await session.execute(update(VoiceJob).where(VoiceJob.id == job.id).values(last_error=note))
    await session.commit()
    await session.refresh(job)
    raise ServiceError(503, note or "Redis enqueue failed.")
