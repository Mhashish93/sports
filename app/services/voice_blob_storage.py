"""Voice memo blobs: local disk (``bucket`` = ``local``) or S3."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.config import Settings

# Must match ``VoiceJob.bucket`` for filesystem-backed memos.
LOCAL_BUCKET = "local"


def _s3_client(settings: "Settings"):
    import boto3

    kwargs: dict[str, str] = {"region_name": (settings.aws_region or "us-east-1").strip() or "us-east-1"}
    ep = settings.aws_endpoint_url.strip()
    if ep:
        kwargs["endpoint_url"] = ep
    ak = (settings.aws_access_key_id or "").strip()
    sk = (settings.aws_secret_access_key or "").strip()
    st = (settings.aws_session_token or "").strip()
    if ak and sk:
        kwargs["aws_access_key_id"] = ak
        kwargs["aws_secret_access_key"] = sk
        if st:
            kwargs["aws_session_token"] = st
    return boto3.client("s3", **kwargs)


def put_voice_object(
    settings: "Settings",
    *,
    bucket: str,
    object_key: str,
    data: bytes,
    content_type: str,
) -> None:
    key = settings.voice_s3_full_key(object_key)
    client = _s3_client(settings)
    try:
        client.put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)
    finally:
        client.close()


def voice_object_exists(settings: "Settings", *, bucket: str, object_key: str) -> bool:
    if bucket == LOCAL_BUCKET:
        from app.core.config import voice_storage_path

        p = voice_storage_path() / PurePosixPath(object_key.replace("\\", "/"))
        return p.is_file()

    key = settings.voice_s3_full_key(object_key)
    client = _s3_client(settings)
    try:
        client.head_object(Bucket=bucket, Key=key)
        return True
    except Exception as e:
        from botocore.exceptions import ClientError

        if isinstance(e, ClientError):
            code = e.response.get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey", "NotFound", "NotFoundException"):
                return False
        return False
    finally:
        client.close()


def download_voice_to_temp_path(settings: "Settings", *, bucket: str, object_key: str) -> Path:
    """Download S3 object to a temp file. Caller must ``unlink`` when finished."""

    key = settings.voice_s3_full_key(object_key)
    client = _s3_client(settings)
    try:
        resp = client.get_object(Bucket=bucket, Key=key)
        body: bytes = resp["Body"].read()
    finally:
        client.close()

    suffix = PurePosixPath(object_key.replace("\\", "/")).suffix or ".bin"

    fd, name = tempfile.mkstemp(prefix="voice-", suffix=suffix)
    try:
        os.write(fd, body)
    finally:
        os.close(fd)
    return Path(name)
