"""Avatar routes: upload and list user person photos for try-on."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import aiofiles
import psycopg2.extras
from fastapi import APIRouter, Form, HTTPException, UploadFile, status

from app.config import settings
from app.db.neon import get_connection
from app.dependencies import CurrentUser
from app.models.schemas import AvatarListResponse, AvatarOut

router = APIRouter(prefix="/avatar", tags=["avatar"])

_ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png"}


@router.post("", response_model=AvatarOut, status_code=status.HTTP_201_CREATED)
async def upload_avatar(
    file: UploadFile,
    user: CurrentUser,
    label: str | None = Form(default=None, max_length=64),
) -> AvatarOut:
    """Upload a person photo to use as the try-on avatar."""
    if file.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INVALID_FILE_TYPE", "message": "Only JPEG and PNG images are accepted"}},
        )

    avatar_dir = Path(settings.upload_dir) / "avatars" / user.id
    avatar_dir.mkdir(parents=True, exist_ok=True)

    avatar_id = uuid.uuid4()
    ext = "jpg" if file.content_type == "image/jpeg" else "png"
    image_path = str(avatar_dir / f"{avatar_id}.{ext}")

    image_bytes = await file.read()
    async with aiofiles.open(image_path, "wb") as f:
        await f.write(image_bytes)

    # First avatar uploaded becomes the default
    now = datetime.now(timezone.utc)
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT COUNT(*) FROM avatars WHERE user_id = %s", (user.id,))
            existing_count = cur.fetchone()["count"]
            is_default = existing_count == 0

            cur.execute(
                "INSERT INTO avatars (id, user_id, image_path, label, is_default, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
                (str(avatar_id), user.id, image_path, label, is_default, now),
            )

    return AvatarOut(
        id=avatar_id,
        user_id=user.id,
        image_path=image_path,
        label=label,
        is_default=is_default,
        created_at=now,
    )


@router.get("", response_model=AvatarListResponse)
def list_avatars(user: CurrentUser) -> AvatarListResponse:
    """List all saved avatars for the current user."""
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, user_id, image_path, label, is_default, created_at
                FROM avatars
                WHERE user_id = %s
                ORDER BY is_default DESC, created_at DESC
                """,
                (user.id,),
            )
            rows = cur.fetchall()

    return AvatarListResponse(
        avatars=[
            AvatarOut(
                id=uuid.UUID(str(row["id"])),
                user_id=str(row["user_id"]),
                image_path=row["image_path"],
                label=row.get("label"),
                is_default=row["is_default"],
                created_at=row["created_at"],
            )
            for row in rows
        ]
    )
