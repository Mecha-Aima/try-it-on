"""Visualize routes: submit try-on job and poll for result."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TypedDict

import aiofiles
import psycopg2.extras
from fastapi import APIRouter, HTTPException, status

from app.config import settings
from app.db.neon import get_connection
from app.dependencies import CurrentUser
from app.models.schemas import JobStatus, VisualizeRequest, VisualizeResponse
from app.tasks import generate_tryon_task


router = APIRouter(prefix="/visualize", tags=["visualize"])
_CATEGORY_ORDER = {
    "dress": 0,
    "top": 1,
    "bottom": 2,
    "shoes": 3,
    "accessory": 4,
}


class _OutfitRow(TypedDict):
    id: str
    image_path: str
    category: str | None
    status: str


@router.post("", response_model=VisualizeResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_tryon(body: VisualizeRequest, user: CurrentUser) -> VisualizeResponse:
    """Enqueue a CatVTON try-on job and return a polling token immediately."""
    item_ids = [str(iid) for iid in body.outfit_item_ids]
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            avatar_row = _select_avatar(cur, avatar_id=str(body.avatar_id), user_id=user.id)
            _mark_avatar_as_default(cur, avatar_id=str(body.avatar_id), user_id=user.id)
            outfit_rows = _select_outfit_rows(cur, item_ids=item_ids, user_id=user.id)

            job_id = uuid.uuid4()
            now = datetime.now(timezone.utc)
            cur.execute(
                """
                INSERT INTO visualize_jobs (id, user_id, status, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (str(job_id), user.id, JobStatus.processing.value, now, now),
            )

    generate_tryon_task.delay(
        str(job_id),
        user.id,
        avatar_row["image_path"],
        list(outfit_rows),
    )

    return VisualizeResponse(
        job_id=job_id,
        status=JobStatus.processing,
    )


@router.get("/{job_id}", response_model=VisualizeResponse)
def get_tryon_result(job_id: uuid.UUID, user: CurrentUser) -> VisualizeResponse:
    """Poll the persisted status of a real visualization job."""
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT status, result_image_path, error_message
                FROM visualize_jobs
                WHERE id = %s AND user_id = %s
                """,
                (str(job_id), user.id),
            )
            row = cur.fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "Visualization job not found"}},
        )

    return VisualizeResponse(
        job_id=job_id,
        status=JobStatus(row["status"]),
        result_image_path=row["result_image_path"],
        error_message=row["error_message"],
    )


def _select_avatar(
    cur: psycopg2.extras.RealDictCursor,
    *,
    avatar_id: str,
    user_id: str,
) -> dict[str, str]:
    cur.execute(
        "SELECT image_path FROM avatars WHERE id = %s AND user_id = %s",
        (avatar_id, user_id),
    )
    avatar_row = cur.fetchone()
    if avatar_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "Avatar not found"}},
        )
    return {"image_path": avatar_row["image_path"]}


def _mark_avatar_as_default(
    cur: psycopg2.extras.RealDictCursor,
    *,
    avatar_id: str,
    user_id: str,
) -> None:
    cur.execute(
        """
        UPDATE avatars
        SET is_default = CASE WHEN id = %s::uuid THEN TRUE ELSE FALSE END
        WHERE user_id = %s
        """,
        (avatar_id, user_id),
    )


def _select_outfit_rows(
    cur: psycopg2.extras.RealDictCursor,
    *,
    item_ids: list[str],
    user_id: str,
) -> list[_OutfitRow]:
    cur.execute(
        """
        SELECT id, image_path, category, status
        FROM wardrobe_items
        WHERE id = ANY(%s::uuid[]) AND user_id = %s
        """,
        (item_ids, user_id),
    )
    rows_by_id = {str(row["id"]): row for row in cur.fetchall()}
    if len(rows_by_id) != len(item_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "One or more outfit items not found"}},
        )

    not_ready = [item_id for item_id in item_ids if rows_by_id[item_id]["status"] != "ready"]
    if not_ready:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "ITEM_NOT_READY", "message": "All outfit items must be ready before visualization"}},
        )

    rows = [
        _OutfitRow(
            id=item_id,
            image_path=rows_by_id[item_id]["image_path"],
            category=rows_by_id[item_id]["category"],
            status=rows_by_id[item_id]["status"],
        )
        for item_id in item_ids
    ]
    return sorted(rows, key=lambda row: (_CATEGORY_ORDER.get(row["category"] or "", 99), item_ids.index(row["id"])))
