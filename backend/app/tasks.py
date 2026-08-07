"""Celery app and background task definitions for try-it-on."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from celery import Celery

from app import storage
from app.ai.resilience import call_with_retry
from app.ai.stubs import tryon_service
from app.config import settings
from app.db.neon import get_connection
from app.models.schemas import JobStatus

logger = logging.getLogger(__name__)

celery_app = Celery(
    "try_it_on",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend or None,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_routes={
        "app.tasks.generate_tryon_task": {"queue": "visualize"},
    },
)


@celery_app.task(name="app.tasks.generate_tryon_task", acks_late=True)
def generate_tryon_task(
    job_id: str,
    user_id: str,
    avatar_path: str,
    outfit_rows: list[dict[str, Any]],
) -> None:
    """Execute a CatVTON try-on job and persist the result to visualize_jobs."""
    _run_visualize_job(
        job_id=job_id,
        user_id=user_id,
        avatar_path=avatar_path,
        outfit_rows=outfit_rows,
    )


def _fetch_image_bytes(path_or_url: str) -> bytes:
    """Fetch raw image bytes from an S3/HTTP URL or local filesystem path."""
    if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
        import requests
        resp = requests.get(path_or_url, timeout=15)
        resp.raise_for_status()
        return resp.content
    return Path(path_or_url).read_bytes()


def _run_visualize_job(
    *,
    job_id: str,
    user_id: str,
    avatar_path: str,
    outfit_rows: list[dict[str, Any]],
) -> None:
    """Fetch images, run CatVTON inference, and persist result/error to visualize_jobs."""
    try:
        avatar_bytes = _fetch_image_bytes(avatar_path)
        outfit_items = [
            (_fetch_image_bytes(row["image_path"]), row["category"] or "top")
            for row in outfit_rows
        ]
        result_bytes = call_with_retry(
            tryon_service.generate_tryon,
            avatar_bytes,
            outfit_items,
            max_retries=2,
            initial_delay=1.0,
        )

        key = f"{user_id}/results_{job_id}.png"
        public_url = storage.upload_file(key, result_bytes, "image/png")

        _update_visualize_job(
            job_id=job_id,
            status=JobStatus.complete.value,
            result_image_path=public_url,
            error_message=None,
        )
    except Exception as exc:
        _update_visualize_job(
            job_id=job_id,
            status=JobStatus.failed.value,
            result_image_path=None,
            error_message=str(exc),
        )


def _update_visualize_job(
    *,
    job_id: str,
    status: str,
    result_image_path: str | None,
    error_message: str | None,
) -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE visualize_jobs
                SET status = %s,
                    result_image_path = %s,
                    error_message = %s,
                    updated_at = %s
                WHERE id = %s
                """,
                (status, result_image_path, error_message, datetime.now(timezone.utc), job_id),
            )
