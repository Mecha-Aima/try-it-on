"""Object storage helpers for Neon Object Storage (S3-compatible).

On startup, a single boto3 S3 client is built from the AWS_* env vars in
backend/.env (loaded via pydantic-settings in config.py).  If those vars are
absent, every function falls back to the local ./uploads/ filesystem so the
app still works in a no-credential dev environment.

Public interface
----------------
upload_file(key, data, content_type) -> str
    Puts *data* at *key* inside the configured bucket.  Returns the public URL
    of the object (bucket is expected to be public_read).

delete_file(key)
    Deletes the object at *key*.  Swallows NoSuchKey silently.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy S3 client — built once on first use, None if not configured.
# ---------------------------------------------------------------------------
_s3_client = None


def _get_client():
    global _s3_client
    if _s3_client is not None:
        return _s3_client

    if not settings.s3_configured:
        return None

    import boto3

    _s3_client = boto3.client(
        "s3",
        region_name=settings.aws_region,
        endpoint_url=settings.aws_endpoint_url_s3,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
        config=boto3.session.Config(signature_version="s3v4"),  # type: ignore[attr-defined]
    )
    return _s3_client


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def upload_file(key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    """Upload *data* to the configured bucket and return its URL.

    Parameters
    ----------
    key:
        S3 object key, e.g. ``"user_abc/item_123.jpg"``.
    data:
        Raw file bytes.
    content_type:
        MIME type string; defaults to ``"application/octet-stream"``.

    Returns
    -------
    str
        The public URL of the stored object.  For a ``public_read`` Neon
        bucket the URL is ``{endpoint}/{bucket}/{key}``.
    """
    client = _get_client()
    if client is None:
        # Fallback: write to local uploads dir and return a relative path.
        # This keeps the app functional when S3 credentials are not set.
        local_path = Path(settings.upload_dir) / key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(data)
        logger.warning("S3 not configured — saved %s to local filesystem", key)
        return str(local_path)

    client.put_object(
        Bucket=settings.neon_storage_bucket,
        Key=key,
        Body=data,
        ContentType=content_type,
    )

    # Neon S3 endpoint uses path-style: {endpoint}/{bucket}/{key}
    endpoint = settings.aws_endpoint_url_s3.rstrip("/")
    return f"{endpoint}/{settings.neon_storage_bucket}/{key}"


def delete_file(key: str) -> None:
    """Delete an object from the bucket.  Silently ignores missing objects."""
    client = _get_client()
    if client is None:
        # Fallback: delete from local filesystem
        local_path = Path(settings.upload_dir) / key
        try:
            local_path.unlink(missing_ok=True)
        except OSError:
            pass
        return

    try:
        client.delete_object(Bucket=settings.neon_storage_bucket, Key=key)
    except Exception as exc:  # noqa: BLE001
        # NoSuchKey and similar errors are non-fatal for deletes
        logger.debug("delete_file(%s) ignored error: %s", key, exc)
