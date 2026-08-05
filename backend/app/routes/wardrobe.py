import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import aiofiles
import psycopg2.extras
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, UploadFile, status

from app.ai.resilience import call_with_retry
from app.ai.stubs import segmentation_service
from app.config import settings
from app.db.neon import get_connection
from app.db.vector import upsert_item
from app.dependencies import CurrentUser
from app.models.schemas import (
    GarmentCategory,
    OccasionTag,
    ProcessingStatus,
    WardrobeItemOut,
    WardrobeItemUpdateRequest,
    WardrobeListResponse,
    WardrobeUploadResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/wardrobe", tags=["wardrobe"])

_ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png"}


def _process_wardrobe_upload(item_id: uuid.UUID, user_id: str, image_path: str, image_bytes: bytes) -> None:
    """Background task to run segmentation, store embeddings, and update item status in NeonDB/ChromaDB."""
    try:
        results = call_with_retry(segmentation_service.segment_and_embed, image_bytes)
        if not results:
            _mark_item_failed(item_id, user_id)
            return

        upload_dir = Path(image_path).parent

        for idx, first in enumerate(results):
            raw_tags = first["tags"]
            category = GarmentCategory(raw_tags["category"]) if raw_tags.get("category") else None
            occasion_tags = [OccasionTag(t) for t in raw_tags.get("occasion_tags", []) if t in OccasionTag._value2member_map_]
            color = raw_tags.get("color")

            if idx == 0:
                current_item_id = str(item_id)
                current_path = image_path
                # Write garment crop over main image path if crop is provided
                if first.get("crop"):
                    with open(current_path, "wb") as f:
                        f.write(first["crop"])
            else:
                child_id = uuid.uuid4()
                current_item_id = str(child_id)
                current_path = str(upload_dir / f"{child_id}.png")
                if first.get("crop"):
                    with open(current_path, "wb") as f:
                        f.write(first["crop"])

            # Store embedding in ChromaDB
            upsert_item(
                user_id=user_id,
                item_id=current_item_id,
                embedding=first["embedding"],
                category=raw_tags.get("category", ""),
                occasion_tags=raw_tags.get("occasion_tags", []),
                color=raw_tags.get("color", ""),
            )

            # Update primary item or insert child item in NeonDB
            now = datetime.now(timezone.utc)
            with get_connection() as conn:
                with conn.cursor() as cur:
                    if idx == 0:
                        cur.execute(
                            """
                            UPDATE wardrobe_items
                            SET status = %s, category = %s, occasion_tags = %s, color = %s, embedding_id = %s, image_path = %s
                            WHERE id = %s AND user_id = %s
                            """,
                            (
                                ProcessingStatus.ready.value,
                                category.value if category else None,
                                [t.value for t in occasion_tags],
                                color,
                                current_item_id,
                                current_path,
                                str(item_id),
                                user_id,
                            ),
                        )
                    else:
                        cur.execute(
                            """
                            INSERT INTO wardrobe_items
                                (id, user_id, image_path, status, category, occasion_tags, color, embedding_id, created_at)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                current_item_id,
                                user_id,
                                current_path,
                                ProcessingStatus.ready.value,
                                category.value if category else None,
                                [t.value for t in occasion_tags],
                                color,
                                current_item_id,
                                now,
                            ),
                        )
                        # name/material/season are manual-override-only fields (set via
                        # PATCH); the auto-tagging pipeline never populates them, so no
                        # value is written here — the columns default to NULL.

    except Exception as exc:
        logger.error("Failed to process wardrobe upload for item %s: %s", item_id, exc)
        _mark_item_failed(item_id, user_id)


def _mark_item_failed(item_id: uuid.UUID, user_id: str) -> None:
    """Mark item status as failed in NeonDB."""
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE wardrobe_items SET status = %s WHERE id = %s AND user_id = %s",
                    (ProcessingStatus.failed.value, str(item_id), user_id),
                )
    except Exception as err:
        logger.error("Failed to mark item %s as failed: %s", item_id, err)


@router.post("/upload", response_model=WardrobeUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_item(
    file: UploadFile,
    user: CurrentUser,
    background_tasks: BackgroundTasks,
) -> WardrobeUploadResponse:
    """Accept an image upload and enqueue asynchronous segmentation + embedding background task."""
    if file.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INVALID_FILE_TYPE", "message": "Only JPEG and PNG images are accepted"}},
        )

    # Persist raw uploaded image
    upload_dir = Path(settings.upload_dir) / user.id
    upload_dir.mkdir(parents=True, exist_ok=True)

    item_id = uuid.uuid4()
    ext = "jpg" if file.content_type == "image/jpeg" else "png"
    filename = f"{item_id}.{ext}"
    image_path = str(upload_dir / filename)

    image_bytes = await file.read()
    async with aiofiles.open(image_path, "wb") as f:
        await f.write(image_bytes)

    now = datetime.now(timezone.utc)
    # Insert record into NeonDB with status 'processing'
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO wardrobe_items
                    (id, user_id, image_path, status, category, occasion_tags, color, embedding_id, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(item_id),
                    user.id,
                    image_path,
                    ProcessingStatus.processing.value,
                    None,
                    [],
                    None,
                    None,
                    now,
                ),
            )

    # Dispatch background processing task
    background_tasks.add_task(_process_wardrobe_upload, item_id, user.id, image_path, image_bytes)

    return WardrobeUploadResponse(
        item=WardrobeItemOut(
            id=item_id,
            user_id=user.id,
            image_path=image_path,
            status=ProcessingStatus.processing,
            category=None,
            occasion_tags=[],
            color=None,
            embedding_id=None,
            created_at=now,
        )
    )


@router.get("/items", response_model=WardrobeListResponse)
def list_items(
    user: CurrentUser,
    category: GarmentCategory | None = Query(default=None),
    occasion: OccasionTag | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> WardrobeListResponse:
    """List wardrobe items with optional tag filtering and pagination."""
    conditions = ["user_id = %s"]
    params: list = [user.id]

    if category is not None:
        conditions.append("category = %s")
        params.append(category.value)

    if occasion is not None:
        conditions.append("%s = ANY(occasion_tags)")
        params.append(occasion.value)

    where = " AND ".join(conditions)

    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(f"SELECT COUNT(*) FROM wardrobe_items WHERE {where}", params)
            total = cur.fetchone()["count"]

            cur.execute(
                f"""
                SELECT id, user_id, image_path, status, category,
                       occasion_tags, color, name, material, season,
                       embedding_id, created_at
                FROM wardrobe_items
                WHERE {where}
                ORDER BY created_at DESC
                LIMIT %s OFFSET %s
                """,
                [*params, limit, offset],
            )
            rows = cur.fetchall()

    items = [_row_to_item(row) for row in rows]
    return WardrobeListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/items/{item_id}", response_model=WardrobeItemOut)
def get_item(item_id: uuid.UUID, user: CurrentUser) -> WardrobeItemOut:
    """Get a single wardrobe item by ID."""
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, user_id, image_path, status, category,
                       occasion_tags, color, name, material, season,
                       embedding_id, created_at
                FROM wardrobe_items
                WHERE id = %s AND user_id = %s
                """,
                (str(item_id), user.id),
            )
            row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": {"code": "NOT_FOUND", "message": "Item not found"}})

    return _row_to_item(row)


@router.patch("/items/{item_id}", response_model=WardrobeItemOut)
def update_item(item_id: uuid.UUID, payload: WardrobeItemUpdateRequest, user: CurrentUser) -> WardrobeItemOut:
    """Manually override auto-tagged fields (or add name/material/season) on an item.

    Partial update — only fields explicitly present in the request body change.
    Used when the user disagrees with the segmentation/embedding pipeline's
    auto-generated category/occasion_tags/color, or wants to add metadata the
    pipeline never infers.
    """
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "VALIDATION_ERROR", "message": "No fields provided to update"}},
        )

    set_clauses: list[str] = []
    params: list = []
    for field, value in updates.items():
        set_clauses.append(f"{field} = %s")
        if field == "category" and value is not None:
            params.append(value.value if hasattr(value, "value") else value)
        elif field == "occasion_tags" and value is not None:
            params.append([t.value if hasattr(t, "value") else t for t in value])
        else:
            params.append(value)

    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"""
                UPDATE wardrobe_items
                SET {", ".join(set_clauses)}
                WHERE id = %s AND user_id = %s
                RETURNING id, user_id, image_path, status, category,
                          occasion_tags, color, name, material, season,
                          embedding_id, created_at
                """,
                [*params, str(item_id), user.id],
            )
            row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": {"code": "NOT_FOUND", "message": "Item not found"}})

    return _row_to_item(row)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: uuid.UUID, user: CurrentUser) -> None:
    """Delete a wardrobe item and its embedding."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM wardrobe_items WHERE id = %s AND user_id = %s RETURNING id",
                (str(item_id), user.id),
            )
            deleted = cur.fetchone()

    if deleted is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": {"code": "NOT_FOUND", "message": "Item not found"}})

    # Best-effort vector store cleanup
    from app.db.vector import delete_item as vector_delete
    try:
        vector_delete(user_id=user.id, item_id=str(item_id))
    except Exception:
        pass  # Vector store deletion is non-critical


def _row_to_item(row: dict) -> WardrobeItemOut:
    """Map a database row dict to a WardrobeItemOut schema."""
    return WardrobeItemOut(
        id=uuid.UUID(str(row["id"])),
        user_id=str(row["user_id"]),
        image_path=row["image_path"],
        status=ProcessingStatus(row["status"]),
        category=GarmentCategory(row["category"]) if row.get("category") else None,
        occasion_tags=[OccasionTag(t) for t in (row.get("occasion_tags") or [])],
        color=row.get("color"),
        name=row.get("name"),
        material=row.get("material"),
        season=row.get("season"),
        embedding_id=row.get("embedding_id"),
        created_at=row["created_at"],
    )
