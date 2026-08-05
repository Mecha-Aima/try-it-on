"""Wardrobe routes: upload, list, get, delete."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import aiofiles
import psycopg2.extras
from fastapi import APIRouter, HTTPException, Query, UploadFile, status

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
    WardrobeListResponse,
    WardrobeUploadResponse,
)

router = APIRouter(prefix="/wardrobe", tags=["wardrobe"])

_ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png"}


@router.post("/upload", response_model=WardrobeUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_item(file: UploadFile, user: CurrentUser) -> WardrobeUploadResponse:
    """Accept an image upload and enqueue segmentation + embedding (stub in Phase 0).

    Phase 0: runs the stub segmentation service synchronously and stores the
    first detected garment's tags. Phase 1 replaces this with an async job queue.
    """
    if file.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INVALID_FILE_TYPE", "message": "Only JPEG and PNG images are accepted"}},
        )

    # Persist the raw image to local storage
    upload_dir = Path(settings.upload_dir) / user.id
    upload_dir.mkdir(parents=True, exist_ok=True)

    item_id = uuid.uuid4()
    ext = "jpg" if file.content_type == "image/jpeg" else "png"
    filename = f"{item_id}.{ext}"
    image_path = str(upload_dir / filename)

    image_bytes = await file.read()
    async with aiofiles.open(image_path, "wb") as f:
        await f.write(image_bytes)

    # Run stub segmentation — returns shape-correct sample data
    results = segmentation_service.segment_and_embed(image_bytes)
    first = results[0] if results else None

    category: GarmentCategory | None = None
    occasion_tags: list[OccasionTag] = []
    color: str | None = None
    embedding_id: str | None = None
    final_status = ProcessingStatus.processing

    if first:
        raw_tags = first["tags"]
        category = GarmentCategory(raw_tags["category"]) if raw_tags.get("category") else None
        occasion_tags = [OccasionTag(t) for t in raw_tags.get("occasion_tags", []) if t in OccasionTag._value2member_map_]
        color = raw_tags.get("color")

        # Store embedding in ChromaDB
        embedding_id = str(item_id)
        upsert_item(
            user_id=user.id,
            item_id=str(item_id),
            embedding=first["embedding"],
            category=raw_tags.get("category", ""),
            occasion_tags=raw_tags.get("occasion_tags", []),
            color=raw_tags.get("color", ""),
        )
        final_status = ProcessingStatus.ready

    # Persist item record to NeonDB
    now = datetime.now(timezone.utc)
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
                    final_status.value,
                    category.value if category else None,
                    [t.value for t in occasion_tags],
                    color,
                    embedding_id,
                    now,
                ),
            )

    return WardrobeUploadResponse(
        item=WardrobeItemOut(
            id=item_id,
            user_id=user.id,
            image_path=image_path,
            status=final_status,
            category=category,
            occasion_tags=occasion_tags,
            color=color,
            embedding_id=embedding_id,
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
                       occasion_tags, color, embedding_id, created_at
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
                       occasion_tags, color, embedding_id, created_at
                FROM wardrobe_items
                WHERE id = %s AND user_id = %s
                """,
                (str(item_id), user.id),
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
        embedding_id=row.get("embedding_id"),
        created_at=row["created_at"],
    )
