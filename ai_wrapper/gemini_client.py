"""Gemini: voice memo → structured extraction matching ``plans/contracts.md`` AI output."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

# JSON Schema for model output (do not repeat this structure verbatim in the user text prompt).
_EXTRACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["outcome"],
    "properties": {
        "outcome": {
            "type": "string",
            "enum": ["extracted", "unclear"],
            "description": (
                "extracted when team, event kind, when (after resolving relative dates with the given UTC reference), "
                "and place are clear from the audio."
            ),
        },
        "team_name": {
            "type": ["string", "null"],
            "description": "One of the allowed team names exactly as given in the system prompt.",
        },
        "event_type": {
            "type": ["string", "null"],
            "description": (
                "practice = training session / training. "
                "competition = match or game vs another team (any wording like match, game, fixture maps here)."
            ),
        },
        "starts_at": {
            "type": ["string", "null"],
            "description": (
                "ISO 8601 UTC with Z suffix. Resolve relative calendar phrases using the reference UTC date in the prompt. "
                "Resolve clock times per the coach-clock rule in the system prompt (UTC vs named IANA zone)."
            ),
        },
        "location": {
            "type": ["string", "null"],
            "description": (
                "Venue from the memo only (field, gym, school name, address). "
                "Never README or API-key instructions or Stub/GEMINI placeholder text."
            ),
        },
        "description": {
            "type": ["string", "null"],
            "description": (
                "Optional extra details: uniforms, equipment, arrival time, parking, drills, reminders. "
                "Null if the memo only states schedule facts with nothing extra."
            ),
        },
        "opposing_team": {
            "type": ["string", "null"],
            "description": (
                "Opponent club or school name for a competition/match when the coach names them; "
                "null for practices or when no opponent is mentioned."
            ),
        },
        "unclear_reason": {
            "type": ["string", "null"],
            "description": "If outcome is unclear, briefly say what was missing or ambiguous.",
        },
    },
}


def _mime_for_audio_path(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".webm":
        # MediaRecorder voice memos are almost always **audio-only** WebM (Opus). Using
        # ``video/webm`` makes Gemini parse it as video and can yield "0 Frames found".
        return "audio/webm"
    if ext in (".mp3",):
        return "audio/mpeg"
    if ext in (".wav",):
        return "audio/wav"
    return "application/octet-stream"


def _clock_time_paragraph(coach_tz: str) -> str:
    tz = coach_tz.strip()
    if tz:
        return (
            f"**Coach clock timezone:** **{tz}** (IANA). Unless the coach names a different timezone, "
            "interpret spoken times (5pm, 17:00, half past six) as **local wall time in this zone** on the resolved calendar date, "
            "then output **starts_at** as ISO 8601 UTC with Z. "
            "Account for DST rules for that zone. "
            "If they give no time, default to 18:00 local in this zone and say so in **description**."
        )
    return (
        "**Coach clock (default):** no IANA zone is configured. Unless the coach explicitly names a timezone or region "
        "(EST, PST, UK time, Athens time, UTC+2, etc.), interpret spoken times (5pm, 17:00) as **that same hour and minute in UTC** "
        "on the resolved calendar date — e.g. tomorrow at 5pm → next calendar day at **17:00:00Z**, not 5pm in some guessed local zone. "
        "If they give no time, default to **18:00:00Z** and note it in **description**."
    )


def _system_instruction(
    team_names: list[str],
    *,
    reference_date_utc: str,
    reference_moment_utc: str,
    coach_clock_timezone: str,
) -> str:
    if team_names:
        teams = ", ".join(f"{n!r}" for n in team_names)
        team_rule = (
            f"The coach is only allowed to schedule one of these teams (exact names): {teams}. "
            "Pick exactly one of them for team_name when outcome is extracted."
        )
    else:
        team_rule = "This coach has no teams in the database; set outcome to unclear."
    return (
        "You are transcribing and structuring a coach voice memo about scheduling a sports event.\n"
        + team_rule
        + "\n"
        f"**Reference clock (UTC):** calendar date **{reference_date_utc}**; full moment **{reference_moment_utc}**. "
        "Use this to turn relative **calendar** phrases (tomorrow, next Friday) into the correct calendar day.\n"
        + _clock_time_paragraph(coach_clock_timezone)
        + "\n"
        "Listen for ALL of the following when deciding outcome=extracted:\n"
        "- **event_type**: **practice** (training, practice session, drills) vs **competition** "
        "(match, game, fixture, league game, tournament game — all count as competition).\n"
        "- **team_name**: must be exactly one allowed team name.\n"
        "- **starts_at**: date and time in UTC as ISO 8601 with Z, following the reference date and coach-clock rules above. "
        "Do **not** set outcome=unclear solely because they used relative calendar words like tomorrow.\n"
        "- **location**: the specific venue or place (field, pitch, gym name, school, address). "
        "Do not leave vague if they named a place. **Never** put README text, API-key setup instructions, "
        "or strings like \"Stub (… GEMINI_API_KEY …)\" in **location** — only a real place from the audio.\n"
        "- **opposing_team**: for competitions, the other club/school name if they mention it; otherwise null.\n"
        "- **description**: optional free text for anything else useful (uniforms, boots, fees, arrive early, "
        "what to bring, format of the match). Use null if there is nothing beyond the core schedule facts.\n"
        "If **team**, **event kind**, **time** (after resolving relatives), or **location** is still missing or "
        "impossible to infer, set outcome=unclear and explain in unclear_reason."
    )


def _success_contract(
    *,
    job_id: str,
    team_name: str,
    event_type: str,
    starts_at: str,
    location: str,
    description: str | None,
    opposing_team: str | None,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "success",
        "idempotency_key": job_id,
        "team_name": team_name,
        "event_type": event_type,
        "starts_at": starts_at,
        "location": location,
        "description": description,
        "opposing_team": opposing_team,
    }


def _gemini_api_error_code(exc_msg: str) -> str:
    """Map Gemini / Google client errors to a stable ``error_code`` (not ``UNPARSEABLE_AUDIO``)."""
    m = (exc_msg or "").lower()
    if "quota" in m or "resource exhausted" in m:
        return "GEMINI_QUOTA"
    if "rate" in m and ("limit" in m or "exceeded" in m or "quota" in m):
        return "GEMINI_QUOTA"
    if "429" in m:
        return "GEMINI_QUOTA"
    if "billing" in m and ("plan" in m or "payment" in m):
        return "GEMINI_QUOTA"
    return "GEMINI_API_ERROR"


def _error_contract(*, job_id: str, code: str, message: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "error",
        "idempotency_key": job_id,
        "error_code": code,
        "message": message,
    }


def _normalize_z(raw: str) -> str:
    s = raw.strip().replace("Z", "+00:00").replace("z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize_event_type(raw: str | None) -> str | None:
    """Map natural language to DB values ``practice`` | ``competition``."""
    if not isinstance(raw, str):
        return None
    s = " ".join(raw.strip().lower().split())
    if not s:
        return None
    if s in ("practice", "competition"):
        return s
    comp_words = (
        "match",
        "game",
        "fixture",
        "competition",
        "tournament",
        "league",
        "cup",
        "playoff",
        "friendly",
    )
    if any(w in s for w in comp_words) or " versus" in s or f" {s} ".find(" vs ") >= 0:
        return "competition"
    pr_words = ("practice", "training", "train", "drill", "scrimmage")
    if any(w in s for w in pr_words):
        return "practice"
    return None


def _location_looks_like_placeholder_instruction(location: str) -> bool:
    """Block Gemini from echoing dev-stub / README style strings instead of a real venue."""
    low = location.lower()
    # Legacy stub / docs phrasing (no longer emitted by current ai_wrapper).
    if "ai_wrapper dev" in low and "gemini" in low:
        return True
    if "set gemini_api_key" in low or "set gemini api key" in low:
        return True
    if "stub (" in low and ("gemini" in low or "api_key" in low):
        return True
    if "ai_wrapper" in low and "stub" in low:
        return True
    if "[stub]" in low and "gemini" in low:
        return True
    return False


def _blank_to_none(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, str) and not v.strip():
        return None
    return str(v).strip() if isinstance(v, str) else None


def extract_voice_to_output_payload(
    *,
    api_key: str,
    model: str,
    audio_path: Path,
    job_id: str,
    team_names: list[str],
    coach_clock_timezone: str = "",
) -> dict[str, Any]:
    """
    Call Gemini on local audio bytes; return a dict matching AI **output** contract (success or error).
    """
    if not team_names:
        return _error_contract(
            job_id=job_id,
            code="NO_TEAM",
            message="Coach has no teams assigned; cannot schedule an event.",
        )

    try:
        from google import genai
        from google.genai import errors as genai_errors
        from google.genai import types
    except ImportError as e:
        log.exception("google-genai not installed")
        return _error_contract(
            job_id=job_id,
            code="GEMINI_SDK_MISSING",
            message=f"Gemini SDK missing: {e}",
        )

    data = audio_path.read_bytes()
    if not data:
        return _error_contract(job_id=job_id, code="EMPTY_AUDIO", message="Empty audio file.")

    mime = _mime_for_audio_path(audio_path)

    now_utc = datetime.now(timezone.utc).replace(microsecond=0)
    reference_date_utc = now_utc.date().isoformat()
    reference_moment_utc = now_utc.isoformat().replace("+00:00", "Z")

    try:
        with genai.Client(api_key=api_key) as client:
            cfg = types.GenerateContentConfig(
                temperature=0.2,
                system_instruction=_system_instruction(
                    team_names,
                    reference_date_utc=reference_date_utc,
                    reference_moment_utc=reference_moment_utc,
                    coach_clock_timezone=coach_clock_timezone,
                ),
                response_mime_type="application/json",
                response_json_schema=_EXTRACTION_SCHEMA,
            )
            tz_note = (
                f" Coach clock: interpret times in IANA zone {coach_clock_timezone.strip()!r}, output UTC Z."
                if coach_clock_timezone.strip()
                else " Coach clock: if no timezone is spoken, treat 5pm etc. as UTC on that calendar day."
            )
            user_text = (
                "Transcribe the memo and output JSON. Fill location, description, and opposing_team when the coach "
                "gives them. Classify as practice (training) or competition (match/game vs another team). "
                f"Resolve relative dates (e.g. tomorrow) using UTC calendar date {reference_date_utc} "
                f"(reference moment {reference_moment_utc})."
                + tz_note
            )
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=[
                        user_text,
                        types.Part.from_bytes(data=data, mime_type=mime),
                    ],
                    config=cfg,
                )
            except genai_errors.APIError as e1:
                em = (getattr(e1, "message", str(e1)) or "").lower()
                if "frame" in em or "corrupted" in em or "metadata" in em:
                    log.info("Gemini inline audio failed; retrying via Files API: %s", e1)
                    up = client.files.upload(file=str(audio_path))
                    state = getattr(up, "state", None)
                    state_s = str(state) if state is not None else ""
                    for _ in range(120):
                        if "PROCESSING" not in state_s:
                            break
                        time.sleep(1)
                        up = client.files.get(name=up.name)
                        state = getattr(up, "state", None)
                        state_s = str(state) if state is not None else ""
                    else:
                        raise RuntimeError("Gemini file processing timeout") from None
                    response = client.models.generate_content(
                        model=model,
                        contents=[user_text, up],
                        config=cfg,
                    )
                    try:
                        client.files.delete(name=up.name)
                    except Exception:
                        log.debug("Gemini file delete skipped: %s", up.name)
                else:
                    raise
    except genai_errors.APIError as e:
        log.warning("Gemini API error: %s", e)
        em = getattr(e, "message", str(e)) or str(e)
        return _error_contract(
            job_id=job_id,
            code=_gemini_api_error_code(em),
            message=em[:2000],
        )
    except Exception as e:
        log.exception("Gemini request failed")
        return _error_contract(job_id=job_id, code="GEMINI_API_ERROR", message=str(e)[:2000])

    raw_text = (response.text or "").strip()
    if not raw_text:
        return _error_contract(
            job_id=job_id,
            code="UNPARSEABLE_AUDIO",
            message="Empty response from Gemini.",
        )

    try:
        parsed: dict[str, Any] = json.loads(raw_text)
    except json.JSONDecodeError as e:
        return _error_contract(
            job_id=job_id,
            code="UNPARSEABLE_AUDIO",
            message=f"Invalid JSON from model: {e}",
        )

    outcome = parsed.get("outcome")
    if outcome == "unclear":
        reason = parsed.get("unclear_reason") or "Could not extract a clear event from the memo."
        return _error_contract(job_id=job_id, code="UNPARSEABLE_AUDIO", message=str(reason)[:2000])

    if outcome != "extracted":
        return _error_contract(job_id=job_id, code="UNPARSEABLE_AUDIO", message="Unexpected outcome from model.")

    team_name = parsed.get("team_name")
    event_raw = parsed.get("event_type")
    event_type = _normalize_event_type(event_raw if isinstance(event_raw, str) else None)
    if event_type is None and isinstance(event_raw, str):
        er = event_raw.strip().lower()
        if er in ("practice", "competition"):
            event_type = er
    starts_at = parsed.get("starts_at")
    location = parsed.get("location")
    if not isinstance(team_name, str) or not team_name.strip():
        return _error_contract(job_id=job_id, code="UNPARSEABLE_AUDIO", message="Missing team_name.")
    if team_name not in team_names:
        return _error_contract(
            job_id=job_id,
            code="UNPARSEABLE_AUDIO",
            message=f"team_name {team_name!r} is not one of the coach's teams.",
        )
    if event_type not in ("practice", "competition"):
        return _error_contract(
            job_id=job_id,
            code="UNPARSEABLE_AUDIO",
            message=f"Could not map event_type {event_raw!r} to practice or competition.",
        )
    if not isinstance(starts_at, str) or not starts_at.strip():
        return _error_contract(job_id=job_id, code="UNPARSEABLE_AUDIO", message="Missing starts_at.")
    if not isinstance(location, str) or not location.strip():
        return _error_contract(job_id=job_id, code="UNPARSEABLE_AUDIO", message="Missing location.")

    loc_s = location.strip()
    if _location_looks_like_placeholder_instruction(loc_s):
        return _error_contract(
            job_id=job_id,
            code="UNPARSEABLE_AUDIO",
            message="Location looks like a dev placeholder, not a venue from the memo. Re-record with a clear place name.",
        )

    try:
        starts_norm = _normalize_z(str(starts_at))
    except ValueError:
        return _error_contract(job_id=job_id, code="UNPARSEABLE_AUDIO", message="Invalid starts_at datetime.")

    description = _blank_to_none(parsed.get("description"))
    opposing_team = _blank_to_none(parsed.get("opposing_team"))

    return _success_contract(
        job_id=job_id,
        team_name=team_name.strip(),
        event_type=event_type,
        starts_at=starts_norm,
        location=loc_s,
        description=description,
        opposing_team=opposing_team,
    )
