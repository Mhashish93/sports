"""Apply AI pipeline output messages to DB (idempotent event insert + email)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Coach, CoachTeam, Event, Team, VoiceJob
from app.services.errors import ServiceError
from app.services.events_service import notify_players_new_event

log = logging.getLogger(__name__)

_ERR_MAX = 4000


def _note_from_error_payload(payload: dict) -> str:
    code = payload.get("error_code")
    msg = payload.get("message")
    parts = [str(p) for p in (code, msg) if p is not None and str(p).strip()]
    s = " — ".join(parts) if parts else "AI processing returned an error."
    return s[:_ERR_MAX]


def _parse_starts_at(raw: str) -> datetime:
    s = raw.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


async def apply_ai_output_success(session: AsyncSession, payload: dict) -> tuple[bool, str]:
    """
    Insert Event from AI success payload. Returns (created_new, reason).
    On duplicate idempotency_key: rollback and return (False, "duplicate").
    """
    try:
        team_name = str(payload["team_name"])
        event_type = str(payload["event_type"])
        idempotency_key = str(payload["idempotency_key"])
    except (KeyError, TypeError) as e:
        raise ServiceError(400, f"Invalid AI output payload: {e}") from e

    if event_type not in ("practice", "competition"):
        raise ServiceError(400, "Invalid event_type in AI output")

    team = (await session.execute(select(Team).where(Team.name == team_name))).scalar_one_or_none()
    if team is None:
        raise ServiceError(400, f"Unknown team_name: {team_name!r}")

    coach_id = (
        await session.scalar(
            select(Coach.id)
            .join(CoachTeam, CoachTeam.coach_id == Coach.id)
            .where(CoachTeam.team_id == team.id)
            .order_by(Coach.id)
            .limit(1)
        )
    )
    if coach_id is None:
        raise ServiceError(400, f"No coach assigned to team {team_name!r}")

    starts_at = _parse_starts_at(str(payload["starts_at"]))
    location = str(payload["location"])
    description = payload.get("description")
    opposing_team = payload.get("opposing_team")

    event = Event(
        team_id=team.id,
        event_type=event_type,
        starts_at=starts_at,
        location=location,
        description=description if description is not None else None,
        opposing_team=opposing_team if opposing_team is not None else None,
        created_by_coach_id=int(coach_id),
        idempotency_key=idempotency_key[:64],
    )
    session.add(event)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        log.info("Skipped duplicate AI event idempotency_key=%s", idempotency_key)
        await session.execute(
            update(VoiceJob)
            .where(VoiceJob.object_key.contains(idempotency_key[:64]))
            .values(status="completed", last_error=None)
        )
        await session.commit()
        return False, "duplicate"
    await session.refresh(event)
    await notify_players_new_event(session, team_id=team.id, event=event)

    await session.execute(
        update(VoiceJob)
        .where(VoiceJob.object_key.contains(idempotency_key))
        .values(status="completed", last_error=None)
    )
    await session.commit()
    return True, "created"


async def apply_ai_output_error(session: AsyncSession, payload: dict) -> None:
    """Mark related voice job failed when possible; append to ``last_error`` so retries do not hide prior causes."""
    key = payload.get("idempotency_key")
    if not key:
        return
    key_s = str(key)[:64]
    note = _note_from_error_payload(payload)
    r = await session.execute(select(VoiceJob).where(VoiceJob.object_key.contains(key_s)))
    jobs = list(r.scalars().all())
    if not jobs:
        log.warning(
            "ai:output error not applied: no VoiceJob with object_key containing idempotency_key=%r "
            "(error_code=%r). Is app.worker_output running against the same Redis as ai_wrapper?",
            key_s,
            payload.get("error_code"),
        )
        return
    for job in jobs:
        prev = (job.last_error or "").strip()
        combined = f"{prev}\n---\n{note}" if prev else note
        job.last_error = combined[:_ERR_MAX]
        job.status = "failed"
    await session.commit()
