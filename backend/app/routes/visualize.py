"""Visualize routes: submit try-on job and poll for result."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import aiofiles
import psycopg2.extras
from fastapi import APIRouter, HTTPException, status

from app.ai.stubs import tryon_service
from app.config import settings
from app.db.neon import get_connection
from app.dependencies import CurrentUser
from app.models.schemas import JobStatus, VisualizeRequest, VisualizeResponse

router = APIRouter(prefix="/visualize", tags=["visualize"])


@router.post("", response_model=VisualizeResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_tryon(body: VisualizeRequest, user: CurrentUser) -> VisualizeResponse:
    """Generate a try-on image for the given outfit + avatar (Phase 0: stub).

    Phase 0 runs the stub TryOnService synchronously and returns immediately.
    Phase 3 replaces this with an async job + CatVTON API call.
    """
    # Validate avatar belongs to user
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT image_path FROM avatars WHERE id = %s AND user_id = %s",
                (str(body.avatar_id), user.id),
            )
            avatar_row = cur.fetchone()

    if avatar_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "Avatar not found"}},
        )

    # Validate all outfit items belong to user
    item_ids = [str(iid) for iid in body.outfit_item_ids]
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT id, image_path FROM wardrobe_items WHERE id = ANY(%s) AND user_id = %s",
                (item_ids, user.id),
            )
            item_rows = cur.fetchall()

    if len(item_rows) != len(item_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "One or more outfit items not found"}},
        )

    job_id = uuid.uuid4()

    try:
        # Load images from disk and call the stub try-on service
        async def _read(path: str) -> bytes:
            async with aiofiles.open(path, "rb") as f:
                return await f.read()

        avatar_bytes = await _read(avatar_row["image_path"])
        outfit_bytes = [await _read(row["image_path"]) for row in item_rows]

        result_bytes = tryon_service.generate_tryon(avatar_bytes, outfit_bytes)

        # Persist the result image
        result_dir = Path(settings.upload_dir) / "results" / user.id
        result_dir.mkdir(parents=True, exist_ok=True)
        result_path = str(result_dir / f"{job_id}.png")

        async with aiofiles.open(result_path, "wb") as f:
            await f.write(result_bytes)

        return VisualizeResponse(
            job_id=job_id,
            status=JobStatus.complete,
            result_image_path=result_path,
        )

    except Exception as exc:
        return VisualizeResponse(
            job_id=job_id,
            status=JobStatus.failed,
            error_message=str(exc),
        )


@router.get("/{job_id}", response_model=VisualizeResponse)
def get_tryon_result(job_id: uuid.UUID, user: CurrentUser) -> VisualizeResponse:
    """Poll the status of a visualization job.

    Phase 0: results are synchronous so this always returns a stub-complete response.
    Phase 3 replaces this with real async job status lookup.
    """
    # Check if result file exists (written by submit_tryon)
    result_path = str(Path(settings.upload_dir) / "results" / user.id / f"{job_id}.png")
    if Path(result_path).exists():
        return VisualizeResponse(
            job_id=job_id,
            status=JobStatus.complete,
            result_image_path=result_path,
        )

    return VisualizeResponse(
        job_id=job_id,
        status=JobStatus.processing,
    )
