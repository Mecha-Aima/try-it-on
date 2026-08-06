"""Saved look routes."""

from __future__ import annotations

import uuid

import psycopg2.extras
from fastapi import APIRouter, HTTPException, Response, status

from app.db.neon import get_connection
from app.dependencies import CurrentUser
from app.models.schemas import SavedLookCreateRequest, SavedLookListResponse, SavedLookOut, WardrobeItemOut

router = APIRouter(prefix="/saved-looks", tags=["saved-looks"])


@router.post("", response_model=SavedLookOut, status_code=status.HTTP_201_CREATED)
def create_saved_look(body: SavedLookCreateRequest, user: CurrentUser) -> SavedLookOut:
    item_ids = [str(item_id) for item_id in body.outfit_item_ids]

    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, user_id, image_path, status, category, occasion_tags, color, name, material, season, embedding_id, created_at
                FROM wardrobe_items
                WHERE id = ANY(%s::uuid[]) AND user_id = %s
                """,
                (item_ids, user.id),
            )
            rows_by_id = {str(row["id"]): row for row in cur.fetchall()}
            if len(rows_by_id) != len(item_ids):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error": {"code": "NOT_FOUND", "message": "One or more wardrobe items were not found"}},
                )

            saved_look_id = uuid.uuid4()
            cover_image_path = rows_by_id[item_ids[0]]["image_path"] if item_ids else None
            cur.execute(
                """
                INSERT INTO saved_looks (id, user_id, name, cover_image_path)
                VALUES (%s, %s, %s, %s)
                RETURNING created_at
                """,
                (str(saved_look_id), user.id, body.name.strip(), cover_image_path),
            )
            created_at = cur.fetchone()["created_at"]

            cur.executemany(
                """
                INSERT INTO saved_look_items (saved_look_id, wardrobe_item_id, position)
                VALUES (%s, %s, %s)
                """,
                [(str(saved_look_id), item_id, index) for index, item_id in enumerate(item_ids)],
            )

    return SavedLookOut(
        id=saved_look_id,
        user_id=user.id,
        name=body.name.strip(),
        cover_image_path=cover_image_path,
        created_at=created_at,
        items=[_row_to_item_out(rows_by_id[item_id]) for item_id in item_ids],
    )


@router.get("", response_model=SavedLookListResponse)
def list_saved_looks(user: CurrentUser) -> SavedLookListResponse:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT sl.id AS saved_look_id,
                       sl.user_id,
                       sl.name,
                       sl.cover_image_path,
                       sl.created_at AS saved_look_created_at,
                       sli.position,
                       wi.id,
                       wi.user_id AS item_user_id,
                       wi.image_path,
                       wi.status,
                       wi.category,
                       wi.occasion_tags,
                       wi.color,
                       wi.name AS item_name,
                       wi.material,
                       wi.season,
                       wi.embedding_id,
                       wi.created_at AS item_created_at
                FROM saved_looks sl
                LEFT JOIN saved_look_items sli
                  ON sli.saved_look_id = sl.id
                LEFT JOIN wardrobe_items wi
                  ON wi.id = sli.wardrobe_item_id
                WHERE sl.user_id = %s
                ORDER BY sl.created_at DESC, sli.position ASC
                """,
                (user.id,),
            )
            rows = cur.fetchall()

    grouped: dict[str, dict] = {}
    order: list[str] = []
    for row in rows:
        saved_look_id = str(row["saved_look_id"])
        if saved_look_id not in grouped:
            grouped[saved_look_id] = {
                "id": uuid.UUID(saved_look_id),
                "user_id": row["user_id"],
                "name": row["name"],
                "cover_image_path": row["cover_image_path"],
                "created_at": row["saved_look_created_at"],
                "items": [],
            }
            order.append(saved_look_id)

        if row.get("id") is not None:
            grouped[saved_look_id]["items"].append(
                WardrobeItemOut(
                    id=uuid.UUID(str(row["id"])),
                    user_id=row["item_user_id"],
                    image_path=row["image_path"],
                    status=row["status"],
                    category=row["category"],
                    occasion_tags=row["occasion_tags"] or [],
                    color=row["color"],
                    name=row["item_name"],
                    material=row["material"],
                    season=row["season"],
                    embedding_id=row["embedding_id"],
                    created_at=row["item_created_at"],
                )
            )

    return SavedLookListResponse(
        saved_looks=[SavedLookOut(**grouped[saved_look_id]) for saved_look_id in order]
    )


@router.delete("/{saved_look_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_look(saved_look_id: uuid.UUID, user: CurrentUser) -> Response:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM saved_looks WHERE id = %s AND user_id = %s",
                (str(saved_look_id), user.id),
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error": {"code": "NOT_FOUND", "message": "Saved look not found"}},
                )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _row_to_item_out(row: dict) -> WardrobeItemOut:
    return WardrobeItemOut(
        id=uuid.UUID(str(row["id"])),
        user_id=row["user_id"],
        image_path=row["image_path"],
        status=row["status"],
        category=row["category"],
        occasion_tags=row["occasion_tags"] or [],
        color=row["color"],
        name=row["name"],
        material=row["material"],
        season=row["season"],
        embedding_id=row["embedding_id"],
        created_at=row["created_at"],
    )
