"""Redis consumer for ``ai:output`` (Plan C): idempotent event insert + voice job status."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import sys
import threading

import redis
from sqlalchemy import update

from app.core.config import get_settings
from app.db.models import VoiceJob
from app.db.session import dispose_engine, get_session_factory
from app.services.ai_output_service import apply_ai_output_error, apply_ai_output_success
from app.services.errors import ServiceError

log = logging.getLogger(__name__)

GROUP = "app_output_workers"


def _ensure_group(r: redis.Redis, stream: str, group: str) -> None:
    try:
        r.xgroup_create(name=stream, groupname=group, id="0", mkstream=True)
    except redis.ResponseError as e:
        if "BUSYGROUP" not in str(e):
            raise


async def _dispatch(session, payload: dict) -> None:
    status = payload.get("status")
    if status == "success":
        await apply_ai_output_success(session, payload)
    elif status == "error":
        await apply_ai_output_error(session, payload)
    else:
        log.warning("Ignoring ai:output message: unknown status=%r", status)


async def _run_worker(
    r: redis.Redis,
    stream: str,
    consumer: str,
    stopping: threading.Event,
) -> None:
    """One long-lived event loop for all DB work (avoids Windows/asyncpg loop teardown bugs)."""
    factory = get_session_factory()
    while not stopping.is_set():
        try:
            resp = await asyncio.to_thread(
                r.xreadgroup,
                GROUP,
                consumer,
                streams={stream: ">"},
                count=10,
                block=5000,
            )
        except redis.RedisError as e:
            log.warning("Redis XREADGROUP: %s", e)
            await asyncio.sleep(1)
            continue
        if not resp:
            continue
        for _sname, messages in resp:
            for msg_id, fields in messages:
                try:
                    body = fields.get("payload")
                    if not body:
                        log.error("Message %s missing payload field", msg_id)
                    else:
                        payload = json.loads(body)
                        async with factory() as session:
                            try:
                                await _dispatch(session, payload)
                            except ServiceError as e:
                                await session.rollback()
                                log.warning("AI output rejected: %s", e.detail)
                                if payload.get("status") == "success":
                                    key = payload.get("idempotency_key")
                                    if key:
                                        key_s = str(key)[:64]
                                        msg = str(e.detail)[:4000]
                                        await session.execute(
                                            update(VoiceJob)
                                            .where(VoiceJob.object_key.contains(key_s))
                                            .values(status="failed", last_error=msg)
                                        )
                                        await session.commit()
                except json.JSONDecodeError as e:
                    log.error("Message %s invalid JSON: %s", msg_id, e)
                except Exception:
                    log.exception("Message %s handler crashed", msg_id)
                finally:
                    try:
                        await asyncio.to_thread(r.xack, stream, GROUP, msg_id)
                    except redis.RedisError:
                        log.exception("XACK failed for %s", msg_id)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    settings = get_settings()
    url = settings.redis_url.strip()
    if not url:
        log.error("REDIS_URL is not set; output worker cannot start.")
        return 1
    stream = settings.redis_stream_ai_output
    consumer = f"out-{os.getpid()}"
    stopping = threading.Event()

    def _stop(*_args: object) -> None:
        stopping.set()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    r = redis.Redis.from_url(url, decode_responses=True)
    try:
        _ensure_group(r, stream, GROUP)
        log.info("Consuming stream %r as group %r consumer %r", stream, GROUP, consumer)
        asyncio.run(_run_worker(r, stream, consumer, stopping))
    finally:
        r.close()
        asyncio.run(dispose_engine())
    return 0


if __name__ == "__main__":
    sys.exit(main())
