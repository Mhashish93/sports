"""
AI wrapper: read ``ai:input``, run Gemini (or stub), emit ``ai:output``.

Run from repo root: ``python -m ai_wrapper.main`` (loads ``app`` settings + ``REDIS_URL``).
Set ``GEMINI_API_KEY`` (or ``GOOGLE_API_KEY`` via config) for real extraction; otherwise a dev stub is used.

Stub placeholder events happen only when **this process** sees no usable API key. Common causes: (1) **two**
``ai_wrapper`` consumers on the same Redis group and only one has the key; (2) **legacy** rows from before the key
was set; (3) an empty ``GOOGLE_API_KEY`` in the environment used to clear a merged key — fixed by reading
``GEMINI_API_KEY`` and ``GOOGLE_API_KEY`` separately (see ``Settings.resolved_gemini_api_key``). Set
``GEMINI_ALLOW_STUB_WITHOUT_KEY=false`` if you want missing-key jobs to fail instead of inserting stub events.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import redis

_REPO_ROOT = Path(__file__).resolve().parents[1]

if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app.core.config import get_settings, voice_storage_path  # noqa: E402
from ai_wrapper.gemini_client import extract_voice_to_output_payload  # noqa: E402
from app.services.voice_blob_storage import LOCAL_BUCKET, download_voice_to_temp_path  # noqa: E402

log = logging.getLogger(__name__)

GROUP = "ai_wrapper_workers"
AI_INPUT_ATTEMPTS_HASH = "voice_ai_input:attempts"
MAX_AI_INPUT_ATTEMPTS = 3


def _clear_input_attempts(r: redis.Redis, job_id: str) -> None:
    try:
        r.hdel(AI_INPUT_ATTEMPTS_HASH, job_id)
    except redis.RedisError:
        log.exception("Redis HDEL attempts for job_id=%s", job_id)


def _bump_input_failures(r: redis.Redis, job_id: str) -> int:
    try:
        return int(r.hincrby(AI_INPUT_ATTEMPTS_HASH, job_id, 1))
    except redis.RedisError as e:
        log.warning("Redis HINCRBY attempts for job_id=%s: %s", job_id, e)
        return MAX_AI_INPUT_ATTEMPTS


def _after_input_failure(
    r: redis.Redis,
    settings,
    *,
    in_stream: str,
    raw_payload: str,
    parsed_payload: dict,
    job_id: str,
    failure_reason: str,
) -> None:
    """Increment per-job failure count; re-queue to ``ai:input`` or move to DLQ."""
    try:
        n = _bump_input_failures(r, job_id)
        dlq_stream = (settings.redis_stream_ai_input_dlq or "ai:input:dlq").strip()
        if n >= MAX_AI_INPUT_ATTEMPTS:
            envelope = {
                "schema_version": 1,
                "original_payload": parsed_payload,
                "attempts": n,
                "last_error": failure_reason[:2000],
            }
            r.xadd(dlq_stream, {"payload": json.dumps(envelope, separators=(",", ":"))})
            _clear_input_attempts(r, job_id)
            log.error("job_id=%s sent to DLQ %r after %s failures", job_id, dlq_stream, n)
        else:
            r.xadd(in_stream, {"payload": raw_payload})
            log.warning("job_id=%s re-queued to %r (failure %s/%s)", job_id, in_stream, n, MAX_AI_INPUT_ATTEMPTS)
    except redis.RedisError:
        log.exception("Redis retry/DLQ handling failed for job_id=%s", job_id)


def _ensure_group(r: redis.Redis, stream: str, group: str) -> None:
    try:
        r.xgroup_create(name=stream, groupname=group, id="0", mkstream=True)
    except redis.ResponseError as e:
        if "BUSYGROUP" not in str(e):
            raise


def _stub_success_payload(*, job_id: str, team_name: str) -> dict:
    """Synthetic success when no API key: **team_name** is taken from the queue (first coach team), not from audio."""
    starts = (datetime.now(timezone.utc) + timedelta(days=1)).replace(microsecond=0)
    return {
        "schema_version": 1,
        "status": "success",
        "idempotency_key": job_id,
        "team_name": team_name,
        "event_type": "practice",
        "starts_at": starts.isoformat().replace("+00:00", "Z"),
        "location": "[stub] Placeholder — ai_wrapper had no GEMINI_API_KEY / GOOGLE_API_KEY",
        "description": (
            "This row was not produced by Gemini. The wrapper had no API key when it handled this job, "
            "so it invented time/location/type for local pipeline testing. The team name matches the first "
            "team on the voice job, not necessarily what was said in the memo. Delete this event or set the key and retry."
        ),
        "opposing_team": None,
    }


def _stub_error_payload(*, job_id: str, message: str, error_code: str = "UNPARSEABLE_AUDIO") -> dict:
    return {
        "schema_version": 1,
        "status": "error",
        "idempotency_key": job_id,
        "error_code": error_code,
        "message": message,
    }


def _unsupported_voice_bucket_message(settings, *, job_bucket: str) -> str:
    """Human-readable reason the job bucket cannot be handled in this process."""
    configured = settings.voice_s3_bucket.strip()
    if job_bucket == LOCAL_BUCKET:
        return f"Unexpected S3-only path for bucket {job_bucket!r}."
    if not settings.voice_uses_s3:
        return (
            f"Job uses storage bucket {job_bucket!r}, but this ai_wrapper process has an empty VOICE_S3_BUCKET "
            f"(only {LOCAL_BUCKET!r} is supported here). Set VOICE_S3_BUCKET to the same value as the API "
            "in .env or Docker env_file. If your IDE injects VOICE_S3_BUCKET= with an empty value, remove it "
            "so repo .env can apply (see app.core.config blank-env fill for VOICE_S3_* / AWS_* / Gemini keys)."
        )
    if job_bucket != configured:
        return (
            f"Bucket mismatch: job has {job_bucket!r}, this worker expects VOICE_S3_BUCKET={configured!r}. "
            "Use the same bucket name for uploads (FastAPI) and for ai_wrapper."
        )
    return (
        f"Unsupported voice bucket {job_bucket!r} "
        f"(expected {LOCAL_BUCKET!r} or VOICE_S3_BUCKET={configured!r})."
    )


def _process_voice_upload(
    settings,
    *,
    job_id: str,
    bucket: str,
    object_key: str,
    team_names: list[str],
) -> dict:
    tmp: Path | None = None
    try:
        if bucket == LOCAL_BUCKET:
            path = voice_storage_path() / object_key.replace("\\", "/")
            if not path.is_file():
                return _stub_error_payload(
                    job_id=job_id, message=f"Voice blob not found at {path}", error_code="VOICE_BLOB_MISSING"
                )
        elif settings.voice_uses_s3 and bucket == settings.voice_s3_bucket.strip():
            try:
                tmp = download_voice_to_temp_path(settings, bucket=bucket, object_key=object_key)
            except Exception as e:
                return _stub_error_payload(
                    job_id=job_id,
                    message=f"S3 download failed: {e}"[:500],
                    error_code="S3_DOWNLOAD_FAILED",
                )
            path = tmp
        else:
            return _stub_error_payload(
                job_id=job_id,
                message=_unsupported_voice_bucket_message(settings, job_bucket=bucket),
                error_code="UNSUPPORTED_BUCKET",
            )

        api_key = settings.resolved_gemini_api_key
        if api_key:
            return extract_voice_to_output_payload(
                api_key=api_key,
                model=settings.gemini_model.strip() or "gemini-2.5-flash",
                audio_path=path,
                job_id=job_id,
                team_names=team_names,
                coach_clock_timezone=settings.gemini_coach_timezone,
            )

        if not settings.gemini_allow_stub_without_key:
            return _stub_error_payload(
                job_id=job_id,
                message=(
                    "GEMINI_API_KEY is empty in this ai_wrapper process; stub events are disabled "
                    "(GEMINI_ALLOW_STUB_WITHOUT_KEY=false). Set the key for every worker, or stop extra ai_wrapper "
                    "consumers that lack the key."
                ),
                error_code="GEMINI_CONFIG",
            )

        log.warning(
            "job_id=%s STUB_SUCCESS (pid=%s): no usable Gemini API key — emitting placeholder event "
            "(GEMINI_API_KEY_nonempty=%s GOOGLE_API_KEY_nonempty=%s). "
            "Team/location are synthetic; not from voice. Second ai_wrapper without a key on the same Redis group can cause this.",
            job_id,
            os.getpid(),
            bool(settings.gemini_api_key.strip()),
            bool(settings.google_api_key.strip()),
        )
        fallback = os.environ.get("AI_STUB_TEAM_NAME", "").strip()
        if fallback:
            name = fallback
        elif team_names:
            name = team_names[0]
        else:
            name = "Nationals"
        return _stub_success_payload(job_id=job_id, team_name=name)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def main() -> int:
    get_settings.cache_clear()
    settings = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    vb = settings.voice_s3_bucket.strip()
    env_vb = (os.environ.get("VOICE_S3_BUCKET") or "<unset>").strip() or "<blank>"
    log.info(
        "ai_wrapper startup pid=%s voice_uses_s3=%s settings.VOICE_S3_BUCKET=%r env.VOICE_S3_BUCKET=%r "
        "voice_s3_prefix=%r LOCAL_BUCKET=%r aws_access_key_id_set=%s redis_url_set=%s streams=%r→%r",
        os.getpid(),
        settings.voice_uses_s3,
        vb or "<empty>",
        env_vb,
        settings.voice_s3_prefix.strip() or "<empty>",
        LOCAL_BUCKET,
        bool((settings.aws_access_key_id or "").strip()),
        bool(settings.redis_url.strip()),
        settings.redis_stream_ai_input,
        settings.redis_stream_ai_output,
    )
    log.info("ai_wrapper module file: %s", Path(__file__).resolve())
    if settings.app_env.lower() == "production" and not settings.resolved_gemini_api_key:
        log.error("app_env=production requires GEMINI_API_KEY or GOOGLE_API_KEY (stub is not allowed).")
        return 1
    if settings.resolved_gemini_api_key:
        log.info("ai_wrapper startup: Gemini API key present — this process will use Gemini.")
    else:
        log.warning(
            "ai_wrapper startup: no GEMINI_API_KEY / GOOGLE_API_KEY — this process will emit stub placeholder events "
            "(pid=%s). Run only one consumer group member with a key, or set GEMINI_ALLOW_STUB_WITHOUT_KEY=false.",
            os.getpid(),
        )
    url = settings.redis_url.strip()
    if not url:
        log.error("REDIS_URL is not set; ai_wrapper cannot start.")
        return 1

    in_stream = settings.redis_stream_ai_input
    out_stream = settings.redis_stream_ai_output
    consumer = f"wrap-{os.getpid()}"
    stopping = False

    def _stop(*_args: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    r = redis.Redis.from_url(url, decode_responses=True)
    try:
        _ensure_group(r, in_stream, GROUP)
        log.info(
            "ai_wrapper reading %r → %r (settings reloaded from .env before each job; Gemini if GEMINI_API_KEY is set)",
            in_stream,
            out_stream,
        )
        while not stopping:
            try:
                resp = r.xreadgroup(GROUP, consumer, streams={in_stream: ">"}, count=5, block=5000)
            except redis.RedisError as e:
                log.warning("Redis XREADGROUP: %s", e)
                continue
            if not resp:
                continue
            for _sname, messages in resp:
                for msg_id, fields in messages:
                    job_id: str | None = None
                    raw_payload: str | None = None
                    parsed_payload: dict | None = None
                    try:
                        raw_payload = fields.get("payload")
                        if not raw_payload:
                            log.error("Message %s missing payload", msg_id)
                            continue
                        try:
                            parsed_payload = json.loads(raw_payload)
                            job_id = str(parsed_payload["job_id"])
                        except (KeyError, TypeError, json.JSONDecodeError) as e:
                            log.error("Bad input message %s: %s", msg_id, e)
                            continue

                        get_settings.cache_clear()
                        settings = get_settings()
                        bucket = str(parsed_payload.get("bucket", "")).strip()
                        object_key = str(parsed_payload["object_key"])
                        raw_teams = parsed_payload.get("team_names")
                        team_names: list[str] = (
                            [str(x) for x in raw_teams] if isinstance(raw_teams, list) else []
                        )
                        if bucket != LOCAL_BUCKET and not (
                            settings.voice_uses_s3 and bucket == settings.voice_s3_bucket.strip()
                        ):
                            out = _stub_error_payload(
                                job_id=job_id,
                                message=_unsupported_voice_bucket_message(settings, job_bucket=bucket),
                                error_code="UNSUPPORTED_BUCKET",
                            )
                        else:
                            out = _process_voice_upload(
                                settings,
                                job_id=job_id,
                                bucket=bucket,
                                object_key=object_key,
                                team_names=team_names,
                            )
                        if out.get("status") == "error":
                            log.warning(
                                "job_id=%s → ai:output error code=%r message=%r",
                                job_id,
                                out.get("error_code"),
                                (out.get("message") or "")[:500],
                            )
                        r.xadd(out_stream, {"payload": json.dumps(out, separators=(",", ":"))})
                        if out.get("status") == "success":
                            _clear_input_attempts(r, job_id)
                        else:
                            reason = str(out.get("message") or out.get("error_code") or "error")[:2000]
                            _after_input_failure(
                                r,
                                settings,
                                in_stream=in_stream,
                                raw_payload=raw_payload,
                                parsed_payload=parsed_payload,
                                job_id=job_id,
                                failure_reason=reason,
                            )
                    except Exception:
                        log.exception("Processing failed for %s", msg_id)
                        if job_id and parsed_payload is not None and raw_payload is not None:
                            try:
                                get_settings.cache_clear()
                                settings = get_settings()
                                err_out = _stub_error_payload(
                                    job_id=job_id,
                                    message="ai_wrapper internal error (see worker logs)",
                                    error_code="WRAPPER_INTERNAL",
                                )
                                r.xadd(out_stream, {"payload": json.dumps(err_out, separators=(",", ":"))})
                                _after_input_failure(
                                    r,
                                    settings,
                                    in_stream=in_stream,
                                    raw_payload=raw_payload,
                                    parsed_payload=parsed_payload,
                                    job_id=job_id,
                                    failure_reason="ai_wrapper internal error",
                                )
                            except redis.RedisError:
                                log.exception("Redis publish after handler crash for %s", msg_id)
                    finally:
                        try:
                            r.xack(in_stream, GROUP, msg_id)
                        except redis.RedisError:
                            log.exception("XACK failed for %s", msg_id)
    finally:
        r.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
