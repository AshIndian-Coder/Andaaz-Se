"""S3 helpers: presigned uploads, clip downloads/remote reads, frame uploads,
frame URLs, chunk cleanup."""

from __future__ import annotations

import re
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from . import config

_BOTO_CFG = Config(retries={"max_attempts": 4, "mode": "standard"})
_s3 = boto3.client("s3", region_name=config.REGION, config=_BOTO_CFG)

# Transfer Acceleration endpoint (only used for presigning browser uploads when
# S3_TRANSFER_ACCELERATION=1 and the bucket has AccelerationConfiguration on).
_s3_accel = None


def _accel_client():
    global _s3_accel
    if _s3_accel is None:
        _s3_accel = boto3.client(
            "s3",
            region_name=config.REGION,
            endpoint_url="https://s3-accelerate.amazonaws.com",
            config=Config(
                retries={"max_attempts": 4, "mode": "standard"},
                s3={"addressing_style": "virtual"},
            ),
        )
    return _s3_accel


_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_name(name: str) -> str:
    """ASCII-safe S3 key segment. Non-Latin names (e.g. "अदरक.mp4") collapse to
    a placeholder but keep their extension so ffprobe/ffmpeg still see a file."""
    base = name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    ext = ""
    if "." in base:
        ext = "." + re.sub(r"[^A-Za-z0-9]", "", base.rsplit(".", 1)[-1])[:10]
    stem = base[: -len(ext)] if ext else base
    stem = _SAFE.sub("-", stem).strip("-._")[:60]
    if not stem:
        stem = "clip"
    return f"{stem}{ext or '.mp4'}"


def presign_upload(file_name: str, content_type: str) -> tuple[str, str]:
    """Return (uploadUrl, s3Key) for a direct browser → S3 PUT."""
    key = f"{config.CLIP_PREFIX}{uuid.uuid4().hex}/{_safe_name(file_name)}"
    client = _accel_client() if config.S3_TRANSFER_ACCELERATION else _s3
    url = client.generate_presigned_url(
        "put_object",
        Params={"Bucket": config.BUCKET, "Key": key, "ContentType": content_type},
        ExpiresIn=config.UPLOAD_URL_TTL,
    )
    return url, key


def head_object(key: str) -> dict | None:
    """HEAD the object. Returns None for missing keys and for any other S3
    failure (boto3 already retried transient errors) — callers treat both as
    "no usable object"."""
    try:
        return _s3.head_object(Bucket=config.BUCKET, Key=key)
    except Exception:
        return None


def object_exists(key: str) -> bool:
    return head_object(key) is not None


def clip_presign_get(key: str, expires: int = 3600) -> str:
    """Presigned GET so ffprobe/ffmpeg can read a big clip straight from S3."""
    return _s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": config.BUCKET, "Key": key},
        ExpiresIn=expires,
    )


def download_clip(key: str, dest: str) -> None:
    _s3.download_file(config.BUCKET, key, dest)


def upload_bytes(key: str, body: bytes, content_type: str) -> None:
    _s3.put_object(Bucket=config.BUCKET, Key=key, Body=body, ContentType=content_type)


def upload_file(key: str, path: str, content_type: str) -> None:
    _s3.upload_file(path, config.BUCKET, key, ExtraArgs={"ContentType": content_type})


def read_json(key: str) -> bytes:
    return _s3.get_object(Bucket=config.BUCKET, Key=key)["Body"].read()


def delete_keys(keys: list[str]) -> None:
    """Best-effort cleanup of temporary audio chunks."""
    if not keys:
        return
    try:
        _s3.delete_objects(
            Bucket=config.BUCKET,
            Delete={"Objects": [{"Key": key} for key in keys], "Quiet": True},
        )
    except Exception:
        pass


def frame_key(job_id: str, index: int) -> str:
    return f"{config.FRAME_PREFIX}{job_id}/frame-{index:02d}.jpg"


def frame_url(key: str) -> str:
    """Presigned GET. 7 days is SigV4's ceiling — long enough for a hackathon
    demo, short enough that the bucket stays private."""
    return _s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": config.BUCKET, "Key": key},
        ExpiresIn=config.FRAME_URL_TTL,
    )
