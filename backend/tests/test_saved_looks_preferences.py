"""Real CRUD tests for Task Group D saved looks and user preferences."""

from __future__ import annotations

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

_MIGRATION_SQL = (Path(__file__).parent.parent / "app" / "db" / "migrations" / "004_saved_looks_preferences.sql").read_text()
_REPO_ROOT = Path(__file__).parent.parent.parent
_TOP_IMAGE = _REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "white-tee.png"
_BOTTOM_IMAGE = _REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "jeans.jpeg"

TEST_USER = UserOut(
    id="test_user_saved_preferences",
    email="saved_preferences@example.com",
    display_name="Saved Preferences",
    created_at=datetime.now(timezone.utc),
)

client = TestClient(app)


def _override_user(user: UserOut):
    def _dep() -> UserOut:
        return user

    return _dep


def _apply_migration() -> None:
    with psycopg2.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(_MIGRATION_SQL)
        conn.commit()


def _cleanup_user() -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM saved_looks WHERE user_id = %s", (TEST_USER.id,))
            cur.execute("DELETE FROM user_preferences WHERE user_id = %s", (TEST_USER.id,))
            cur.execute("DELETE FROM wardrobe_items WHERE user_id = %s", (TEST_USER.id,))
        conn.commit()


def _seed_ready_item(*, image_path: Path, category: str, color: str) -> str:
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
                    str(image_path),
                    category,
                    ["casual"],
                    color,
                    item_id,
                    datetime.now(timezone.utc),
                ),
            )
        conn.commit()
    return item_id


def test_saved_looks_crud():
    _apply_migration()
    _cleanup_user()
    try:
        top_id = _seed_ready_item(image_path=_TOP_IMAGE, category="top", color="white")
        bottom_id = _seed_ready_item(image_path=_BOTTOM_IMAGE, category="bottom", color="blue")

        app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
        try:
            create_response = client.post(
                "/saved-looks",
                json={"name": "Office Capsule", "outfit_item_ids": [top_id, bottom_id]},
            )
            assert create_response.status_code == 201, create_response.text
            saved_look = create_response.json()
            assert saved_look["name"] == "Office Capsule"
            assert len(saved_look["items"]) == 2
            assert saved_look["cover_image_path"]

            list_response = client.get("/saved-looks")
            assert list_response.status_code == 200, list_response.text
            looks = list_response.json()["saved_looks"]
            assert len(looks) == 1
            assert looks[0]["id"] == saved_look["id"]
            assert [item["id"] for item in looks[0]["items"]] == [top_id, bottom_id]

            delete_response = client.delete(f'/saved-looks/{saved_look["id"]}')
            assert delete_response.status_code == 204, delete_response.text

            empty_response = client.get("/saved-looks")
            assert empty_response.status_code == 200, empty_response.text
            assert empty_response.json()["saved_looks"] == []
        finally:
            app.dependency_overrides.pop(get_current_user, None)
    finally:
        _cleanup_user()


def test_user_preferences_get_put_roundtrip():
    _apply_migration()
    _cleanup_user()
    try:
        app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
        try:
            empty_response = client.get("/users/me/preferences")
            assert empty_response.status_code == 200, empty_response.text
            assert empty_response.json()["style_archetypes"] == []
            assert empty_response.json()["favorite_colors"] == []
            assert empty_response.json()["preferred_occasions"] == []

            put_response = client.put(
                "/users/me/preferences",
                json={
                    "style_archetypes": ["Minimalist", "Business"],
                    "favorite_colors": ["#111111", "#274A84"],
                    "preferred_occasions": ["Work", "Travel"],
                },
            )
            assert put_response.status_code == 200, put_response.text
            updated = put_response.json()
            assert updated["style_archetypes"] == ["Minimalist", "Business"]
            assert updated["favorite_colors"] == ["#111111", "#274A84"]
            assert updated["preferred_occasions"] == ["Work", "Travel"]
            assert updated["updated_at"] is not None

            get_response = client.get("/users/me/preferences")
            assert get_response.status_code == 200, get_response.text
            fetched = get_response.json()
            assert fetched["style_archetypes"] == ["Minimalist", "Business"]
            assert fetched["favorite_colors"] == ["#111111", "#274A84"]
            assert fetched["preferred_occasions"] == ["Work", "Travel"]
        finally:
            app.dependency_overrides.pop(get_current_user, None)
    finally:
        _cleanup_user()
