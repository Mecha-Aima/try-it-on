import logging
import uuid
from datetime import datetime, timezone

import psycopg2.extras
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, UploadFile, status

from app.ai.resilience import call_with_retry
from app.ai.stubs import segmentation_service
from app.config import settings
from app.db.neon import get_connection
from app.db.vector import upsert_item
from app import storage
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


def _process_wardrobe_upload(item_id: uuid.UUID, user_id: str, image_url: str, image_bytes: bytes) -> None:
    """Background task to run segmentation, store embeddings, and update item status in NeonDB/ChromaDB."""
    try:
        results = call_with_retry(segmentation_service.segment_and_embed, image_bytes)
        if not results:
            _mark_item_failed(item_id, user_id)
            return

        for idx, first in enumerate(results):
            raw_tags = first["tags"]
            category = GarmentCategory(raw_tags["category"]) if raw_tags.get("category") else None
            occasion_tags = [OccasionTag(t) for t in raw_tags.get("occasion_tags", []) if t in OccasionTag._value2member_map_]
            color = raw_tags.get("color")

            if idx == 0:
                current_item_id = str(item_id)
                # Re-upload cropped garment over the original key if crop is provided
                if first.get("crop"):
                    orig_key = f"{user_id}/{item_id}.jpg"
                    current_url = storage.upload_file(orig_key, first["crop"], "image/jpeg")
                else:
                    current_url = image_url
            else:
                child_id = uuid.uuid4()
                current_item_id = str(child_id)
                crop_bytes = first.get("crop") or image_bytes
                child_key = f"{user_id}/{child_id}.png"
                current_url = storage.upload_file(child_key, crop_bytes, "image/png")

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
                                current_url,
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
                                current_url,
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
    """Accept an image upload, store it in Neon Object Storage, and enqueue background processing."""
    if file.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INVALID_FILE_TYPE", "message": "Only JPEG and PNG images are accepted"}},
        )

    item_id = uuid.uuid4()
    ext = "jpg" if file.content_type == "image/jpeg" else "png"
    content_type = file.content_type or "image/jpeg"

    image_bytes = await file.read()

    # Upload raw image to Neon Object Storage (or local fallback)
    key = f"{user.id}/{item_id}.{ext}"
    image_url = storage.upload_file(key, image_bytes, content_type)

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
                    image_url,
                    ProcessingStatus.processing.value,
                    None,
                    [],
                    None,
                    None,
                    now,
                ),
            )

    # Dispatch background processing task
    background_tasks.add_task(_process_wardrobe_upload, item_id, user.id, image_url, image_bytes)

    return WardrobeUploadResponse(
        item=WardrobeItemOut(
            id=item_id,
            user_id=user.id,
            image_path=image_url,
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
        params.append(category.value if hasattr(category, "value") else str(category))

    if occasion is not None:
        conditions.append("%s = ANY(occasion_tags)")
        params.append(occasion.value if hasattr(occasion, "value") else str(occasion))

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
    """Delete a wardrobe item, its embedding, and its stored image."""
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "DELETE FROM wardrobe_items WHERE id = %s AND user_id = %s RETURNING id, image_path",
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

    # Best-effort S3 object cleanup (key pattern: user_id/item_id.ext)
    try:
        image_path = deleted.get("image_path", "")
        if image_path and not image_path.startswith("/"):
            # Extract key from the full URL: everything after bucket name
            bucket = f"/{settings.neon_storage_bucket}/"
            if bucket in image_path:
                key = image_path.split(bucket, 1)[1]
                storage.delete_file(key)
    except Exception:
        pass  # Image cleanup is non-critical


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
