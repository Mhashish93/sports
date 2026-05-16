"""Redis Streams producers (Plan C). Sync client for use from asyncio.to_thread."""

from __future__ import annotations

import json
import logging

import redis

from app.core.config import get_settings

log = logging.getLogger(__name__)


def enqueue_ai_input(payload: dict) -> bool:
    """XADD to ``ai:input`` with field ``payload`` = JSON string. Returns False if Redis is not configured."""
    settings = get_settings()
    url = settings.redis_url.strip()
    if not url:
        return False
    body = json.dumps(payload, separators=(",", ":"))
    client = redis.Redis.from_url(url, decode_responses=True)
    try:
        client.xadd(settings.redis_stream_ai_input, {"payload": body})
        return True
    except redis.RedisError as e:
        log.warning("Redis XADD failed: %s", e)
        return False
    finally:
        client.close()
