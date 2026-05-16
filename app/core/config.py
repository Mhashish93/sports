"""Pydantic settings plus repo-root ``.env`` / overlay loading.

Blank values in the process environment (common from IDEs) must not hide non-empty
values from disk for optional keys like ``VOICE_S3_BUCKET`` and ``AWS_*``; see
``_load_repo_dotenv`` below.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values, load_dotenv
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _overlay_path(root: Path) -> Path:
    prod = os.getenv("APP_ENV", "local").lower() == "production"
    return root / (".env.production" if prod else ".env.local")


def _env_file_paths() -> tuple[Path, ...]:
    root = _project_root()
    out: list[Path] = []
    base = root / ".env"
    if base.is_file():
        out.append(base)
    extra = _overlay_path(root)
    if extra.is_file():
        out.append(extra)
    return tuple(out)


def _env_files_for_pydantic() -> tuple[str, ...]:
    return tuple(str(p) for p in _env_file_paths())


# Fill ``os.environ`` from merged file values when the current value is blank-only.
_REPO_ENV_BLANK_FILL_KEYS: frozenset[str] = frozenset(
    {
        "VOICE_S3_BUCKET",
        "VOICE_S3_PREFIX",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_DEFAULT_REGION",
        "AWS_REGION",
        "AWS_ENDPOINT_URL",
        "S3_ENDPOINT_URL",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
    }
)


def _load_repo_dotenv() -> None:
    root = _project_root()
    merged: dict[str, str | None] = {}
    for path in _env_file_paths():
        merged.update(dotenv_values(path))

    base = root / ".env"
    if base.is_file():
        load_dotenv(base, override=False)
    overlay = _overlay_path(root)
    if overlay.is_file():
        load_dotenv(overlay, override=True)

    for key in _REPO_ENV_BLANK_FILL_KEYS:
        raw = merged.get(key)
        if raw is None:
            continue
        val = str(raw).strip()
        if not val:
            continue
        if (os.environ.get(key, "") or "").strip():
            continue
        os.environ[key] = val


_load_repo_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_env_files_for_pydantic() or (),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local"
    database_url: str

    supabase_jwt_secret: str = Field(
        default="",
        validation_alias=AliasChoices("SUPABASE_JWT_SECRET", "supabase_jwt_secret"),
    )
    supabase_jwt_audience: str = Field(
        default="authenticated",
        validation_alias=AliasChoices("SUPABASE_JWT_AUDIENCE", "supabase_jwt_audience"),
    )

    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        validation_alias=AliasChoices("CORS_ORIGINS", "cors_origins"),
    )

    smtp_host: str = Field(default="127.0.0.1", validation_alias=AliasChoices("SMTP_HOST", "smtp_host"))
    smtp_port: int = Field(default=1025, validation_alias=AliasChoices("SMTP_PORT", "smtp_port"))
    smtp_user: str = Field(default="", validation_alias=AliasChoices("SMTP_USER", "smtp_user"))
    smtp_password: str = Field(default="", validation_alias=AliasChoices("SMTP_PASSWORD", "smtp_password"))
    smtp_from: str = Field(
        default="noreply@localhost",
        validation_alias=AliasChoices("SMTP_FROM", "smtp_from"),
    )

    invite_expiry_days: int = Field(
        default=14,
        validation_alias=AliasChoices("INVITE_EXPIRY_DAYS", "invite_expiry_days"),
    )

    voice_storage_dir: str = Field(
        default="",
        validation_alias=AliasChoices("VOICE_STORAGE_DIR", "voice_storage_dir"),
    )
    voice_max_upload_bytes: int = Field(
        default=25 * 1024 * 1024,
        validation_alias=AliasChoices("VOICE_MAX_UPLOAD_BYTES", "voice_max_upload_bytes"),
    )
    voice_s3_bucket: str = Field(default="", validation_alias=AliasChoices("VOICE_S3_BUCKET", "voice_s3_bucket"))
    voice_s3_prefix: str = Field(
        default="",
        validation_alias=AliasChoices("VOICE_S3_PREFIX", "voice_s3_prefix"),
    )
    aws_region: str = Field(
        default="us-east-1",
        validation_alias=AliasChoices("AWS_DEFAULT_REGION", "AWS_REGION", "aws_region"),
    )
    aws_endpoint_url: str = Field(
        default="",
        validation_alias=AliasChoices("AWS_ENDPOINT_URL", "S3_ENDPOINT_URL", "aws_endpoint_url"),
    )
    aws_access_key_id: str = Field(
        default="",
        validation_alias=AliasChoices("AWS_ACCESS_KEY_ID", "aws_access_key_id"),
    )
    aws_secret_access_key: str = Field(
        default="",
        validation_alias=AliasChoices("AWS_SECRET_ACCESS_KEY", "aws_secret_access_key"),
    )
    aws_session_token: str = Field(
        default="",
        validation_alias=AliasChoices("AWS_SESSION_TOKEN", "aws_session_token"),
    )

    redis_url: str = Field(default="", validation_alias=AliasChoices("REDIS_URL", "redis_url"))
    redis_stream_ai_input: str = Field(
        default="ai:input",
        validation_alias=AliasChoices("REDIS_STREAM_AI_INPUT", "redis_stream_ai_input"),
    )
    redis_stream_ai_output: str = Field(
        default="ai:output",
        validation_alias=AliasChoices("REDIS_STREAM_AI_OUTPUT", "redis_stream_ai_output"),
    )
    redis_stream_ai_input_dlq: str = Field(
        default="ai:input:dlq",
        validation_alias=AliasChoices("REDIS_STREAM_AI_INPUT_DLQ", "redis_stream_ai_input_dlq"),
    )

    # Separate fields so an empty shell ``GOOGLE_API_KEY`` does not override ``GEMINI_API_KEY`` from ``.env``.
    gemini_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("GEMINI_API_KEY", "gemini_api_key"),
    )
    google_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("GOOGLE_API_KEY", "google_api_key"),
    )
    gemini_model: str = Field(
        default="gemini-2.5-flash",
        validation_alias=AliasChoices("GEMINI_MODEL", "gemini_model"),
    )
    gemini_coach_timezone: str = Field(
        default="",
        validation_alias=AliasChoices("GEMINI_COACH_TIMEZONE", "gemini_coach_timezone"),
    )
    gemini_allow_stub_without_key: bool = Field(
        default=True,
        validation_alias=AliasChoices("GEMINI_ALLOW_STUB_WITHOUT_KEY", "gemini_allow_stub_without_key"),
    )

    @property
    def resolved_gemini_api_key(self) -> str:
        for raw in (self.gemini_api_key, self.google_api_key):
            s = (raw or "").strip()
            if s:
                return s
        return ""

    @property
    def voice_uses_s3(self) -> bool:
        return bool(self.voice_s3_bucket.strip())

    def voice_s3_full_key(self, object_key: str) -> str:
        p = self.voice_s3_prefix.strip().strip("/")
        k = str(object_key).replace("\\", "/").lstrip("/")
        return f"{p}/{k}" if p else k


@lru_cache
def get_settings() -> Settings:
    return Settings()


def voice_storage_path() -> Path:
    s = get_settings()
    if s.voice_storage_dir.strip():
        return Path(s.voice_storage_dir).expanduser().resolve()
    return _project_root() / "var" / "voice_uploads"
