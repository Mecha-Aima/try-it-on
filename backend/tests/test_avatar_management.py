"""Real end-to-end tests for Phase 3 Task Group B avatar management."""

from __future__ import annotations

import io
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
from fastapi.testclient import TestClient

_env_path = Path(__file__).parent.parent / ".env"
if _env_path.exists():
    for _line in _env_path.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            if _k not in os.environ:
                os.environ[_k] = _v.strip().strip('"').strip("'")

from app.config import settings
from app.db.neon import get_connection
from app.dependencies import get_current_user
from app.main import app
from app.models.schemas import UserOut

_MIGRATION_SQL = (Path(__file__).parent.parent / "app" / "db" / "migrations" / "003_visualize_jobs.sql").read_text()

TEST_USER = UserOut(
    id="test_user_avatar_management",
    email="avatar_management@example.com",
    display_name="Avatar Management",
    created_at=datetime.now(timezone.utc),
)

client = TestClient(app)

_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDAT\x08\xd7c\xf8\xcf"
    b"\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _override_user(user: UserOut):
    def _dep() -> UserOut:
        return user

    return _dep


def _apply_visualize_migration() -> None:
    with psycopg2.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(_MIGRATION_SQL)
        conn.commit()


def _cleanup_user() -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM visualize_jobs WHERE user_id = %s", (TEST_USER.id,))
            cur.execute("DELETE FROM avatars WHERE user_id = %s", (TEST_USER.id,))
            cur.execute("DELETE FROM wardrobe_items WHERE user_id = %s", (TEST_USER.id,))
        conn.commit()


def _seed_ready_item_with_missing_file() -> str:
    item_id = str(uuid.uuid4())
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO wardrobe_items
                (id, user_id, image_path, status, category, occasion_tags, color, embedding_id, created_at)
                VALUES (%s, %s, %s, 'ready', %s, %s, %s, %s, %s)
                """,
                (
                    item_id,
                    TEST_USER.id,
                    f"/tmp/nonexistent-{item_id}.png",
                    "top",
                    ["casual"],
                    "white",
                    item_id,
                    datetime.now(timezone.utc),
                ),
            )
        conn.commit()
    return item_id


def _upload_avatar(filename: str, label: str | None = None) -> dict:
    app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
    try:
        data: dict[str, tuple[str, io.BytesIO, str] | str] = {
            "file": (filename, io.BytesIO(_PNG_BYTES), "image/png"),
        }
        if label is not None:
            data["label"] = label
        response = client.post("/avatar", files={"file": data["file"]}, data={"label": label} if label is not None else None)
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 201, response.text
    return response.json()


def _list_avatars() -> list[dict]:
    app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
    try:
        response = client.get("/avatar")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200, response.text
    return response.json()["avatars"]


def test_avatar_upload_keeps_single_default():
    _cleanup_user()
    try:
        first = _upload_avatar("first.png", label="First avatar")
        second = _upload_avatar("second.png", label="Second avatar")

        avatars = _list_avatars()

        assert first["is_default"] is True
        assert second["is_default"] is False
        assert len(avatars) == 2
        assert avatars[0]["id"] == first["id"]
        assert avatars[0]["is_default"] is True
        assert sum(1 for avatar in avatars if avatar["is_default"]) == 1
    finally:
        _cleanup_user()


def test_visualize_submit_marks_last_used_avatar_as_default():
    _apply_visualize_migration()
    _cleanup_user()
    try:
        first = _upload_avatar("first.png", label="First avatar")
        second = _upload_avatar("second.png", label="Second avatar")
        item_id = _seed_ready_item_with_missing_file()

        app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
        try:
            response = client.post(
                "/visualize",
                json={"avatar_id": second["id"], "outfit_item_ids": [item_id]},
            )
        finally:
            app.dependency_overrides.pop(get_current_user, None)

        assert response.status_code == 202, response.text
        assert response.json()["status"] == "processing"

        avatars = _list_avatars()
        by_id = {avatar["id"]: avatar for avatar in avatars}

        assert by_id[first["id"]]["is_default"] is False
        assert by_id[second["id"]]["is_default"] is True
        assert sum(1 for avatar in avatars if avatar["is_default"]) == 1
    finally:
        _cleanup_user()
