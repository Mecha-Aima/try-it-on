"""Minimal unit test for Celery task dispatch from POST /visualize.

Verifies success criterion #2 from the EDA implementation plan:
  - POST /visualize returns 202 with a job_id
  - generate_tryon_task.delay() is called with the correct positional args
  - No CatVTON inference is invoked at dispatch time

This complements the full e2e tests in test_visualize_pipeline.py (which run
the task synchronously via task_always_eager=True in conftest.py). This test
focuses solely on the dispatch boundary — that the route hands off to the task
queue rather than running inline.
"""

from __future__ import annotations

import io
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import psycopg2
import pytest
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
from app.dependencies import get_current_user
from app.main import app
from app.models.schemas import UserOut
from app.db.neon import get_connection

_REPO_ROOT = Path(__file__).parent.parent.parent
_GARMENT_TOP = _REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "white-tee.png"
_MIGRATION_SQL = (
    Path(__file__).parent.parent / "app" / "db" / "migrations" / "003_visualize_jobs.sql"
).read_text()

DISPATCH_USER = UserOut(
    id="test_user_dispatch",
    email="dispatch@example.com",
    display_name="Dispatch Test",
    created_at=datetime.now(timezone.utc),
)

client = TestClient(app)


def _override_user(user: UserOut):
    def _dep() -> UserOut:
        return user

    return _dep


def _apply_visualize_migration() -> None:
    with psycopg2.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(_MIGRATION_SQL)
        conn.commit()


def _cleanup_user(user_id: str) -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM visualize_jobs WHERE user_id = %s", (user_id,))
            cur.execute("DELETE FROM avatars WHERE user_id = %s", (user_id,))
            cur.execute("DELETE FROM wardrobe_items WHERE user_id = %s", (user_id,))
        conn.commit()


def _seed_ready_item(*, user_id: str, image_path: Path, category: str) -> str:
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
                    user_id,
                    str(image_path),
                    category,
                    ["casual"],
                    "white",
                    item_id,
                    datetime.now(timezone.utc),
                ),
            )
        conn.commit()
    return item_id


def _upload_avatar_for(user: UserOut, *, content: bytes) -> str:
    app.dependency_overrides[get_current_user] = _override_user(user)
    try:
        response = client.post(
            "/avatar",
            files={"file": ("avatar.png", io.BytesIO(content), "image/png")},
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture(autouse=True)
def dispatch_db_ready():
    _apply_visualize_migration()
    _cleanup_user(DISPATCH_USER.id)
    yield
    _cleanup_user(DISPATCH_USER.id)


def test_post_visualize_dispatches_celery_task_and_returns_202():
    """POST /visualize must call generate_tryon_task.delay() and return 202 immediately.

    The task body (CatVTON inference) must NOT run during the HTTP request —
    only the dispatch (delay call) should happen. This confirms the route hands
    off to the task queue rather than blocking inline.
    """
    avatar_id = _upload_avatar_for(DISPATCH_USER, content=_GARMENT_TOP.read_bytes())
    top_id = _seed_ready_item(
        user_id=DISPATCH_USER.id, image_path=_GARMENT_TOP, category="top"
    )

    mock_async_result = MagicMock()
    mock_async_result.id = str(uuid.uuid4())

    with patch("app.tasks.generate_tryon_task.delay", return_value=mock_async_result) as mock_delay:
        app.dependency_overrides[get_current_user] = _override_user(DISPATCH_USER)
        try:
            response = client.post(
                "/visualize",
                json={"avatar_id": avatar_id, "outfit_item_ids": [top_id]},
            )
        finally:
            app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "processing"
    assert "job_id" in body
    assert uuid.UUID(body["job_id"])  # valid UUID

    # Confirm the task was dispatched exactly once with the correct args
    mock_delay.assert_called_once()
    call_args = mock_delay.call_args
    dispatched_job_id = call_args.args[0]
    dispatched_user_id = call_args.args[1]
    assert dispatched_job_id == body["job_id"]
    assert dispatched_user_id == DISPATCH_USER.id
    # avatar_path and outfit_rows are positional args 2 and 3 — just verify they are present
    assert len(call_args.args) == 4

    # Confirm the visualize_jobs row was created with status=processing
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT status FROM visualize_jobs WHERE id = %s AND user_id = %s",
                (body["job_id"], DISPATCH_USER.id),
            )
            row = cur.fetchone()
    assert row is not None
    assert row[0] == "processing"
