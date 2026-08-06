"""Real end-to-end tests for the Phase 3 visualize pipeline."""

import io
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
import pytest
import requests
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
_GARMENT_BOTTOM = _REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "jeans.jpeg"
_MIGRATION_SQL = (Path(__file__).parent.parent / "app" / "db" / "migrations" / "003_visualize_jobs.sql").read_text()
_PERSON_FIXTURE_URL = "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=900&h=1400&fit=crop&auto=format"

SUCCESS_USER = UserOut(
    id="test_user_visualize_success",
    email="visualize_success@example.com",
    display_name="Visualize Success",
    created_at=datetime.now(timezone.utc),
)

FAIL_USER = UserOut(
    id="test_user_visualize_fail",
    email="visualize_fail@example.com",
    display_name="Visualize Fail",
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


def _person_fixture_bytes() -> bytes:
    try:
        response = requests.get(_PERSON_FIXTURE_URL, timeout=30)
        response.raise_for_status()
        return response.content
    except Exception:
        return _GARMENT_TOP.read_bytes()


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


def _upload_avatar_for(user: UserOut, *, filename: str, content: bytes) -> str:
    app.dependency_overrides[get_current_user] = _override_user(user)
    try:
        response = client.post(
            "/avatar",
            files={"file": (filename, io.BytesIO(content), "image/png")},
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _poll_visualize(job_id: str, user: UserOut, *, timeout_seconds: int = 240) -> dict:
    deadline = time.time() + timeout_seconds
    app.dependency_overrides[get_current_user] = _override_user(user)
    try:
        while time.time() < deadline:
            response = client.get(f"/visualize/{job_id}")
            assert response.status_code == 200, response.text
            data = response.json()
            if data["status"] in ("complete", "failed"):
                return data
            time.sleep(1.0)
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    pytest.fail(f"Visualization job {job_id} did not finish within {timeout_seconds}s")


def _skip_if_space_unreachable(data: dict) -> None:
    message = (data.get("error_message") or "").lower()
    if any(token in message for token in ("space", "503", "429", "queue", "timeout", "network", "connection")):
        pytest.skip(f"CatVTON Space unavailable for live test: {data['error_message']}")


@pytest.fixture(autouse=True)
def visualize_db_ready():
    _apply_visualize_migration()
    _cleanup_user(SUCCESS_USER.id)
    _cleanup_user(FAIL_USER.id)
    yield
    _cleanup_user(SUCCESS_USER.id)
    _cleanup_user(FAIL_USER.id)


def test_visualize_submit_and_poll_real_catvton():
    avatar_id = _upload_avatar_for(SUCCESS_USER, filename="avatar.png", content=_person_fixture_bytes())
    top_id = _seed_ready_item(user_id=SUCCESS_USER.id, image_path=_GARMENT_TOP, category="top")
    bottom_id = _seed_ready_item(user_id=SUCCESS_USER.id, image_path=_GARMENT_BOTTOM, category="bottom")

    app.dependency_overrides[get_current_user] = _override_user(SUCCESS_USER)
    try:
        response = client.post(
            "/visualize",
            json={"avatar_id": avatar_id, "outfit_item_ids": [top_id, bottom_id]},
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "processing"

    final = _poll_visualize(body["job_id"], SUCCESS_USER)
    if final["status"] == "failed":
        _skip_if_space_unreachable(final)
        pytest.fail(final["error_message"])

    assert final["status"] == "complete"
    if final["result_image_path"].startswith("http"):
        assert "storage" in final["result_image_path"] or SUCCESS_USER.id in final["result_image_path"]
    else:
        assert final["result_image_path"].startswith(f"/uploads/results/{SUCCESS_USER.id}/")
        saved_file = Path(settings.upload_dir) / "results" / SUCCESS_USER.id / f"{body['job_id']}.png"
        assert saved_file.exists()
        assert saved_file.stat().st_size > 0


def test_visualize_job_records_failed_status_for_invalid_avatar_bytes():
    avatar_id = _upload_avatar_for(FAIL_USER, filename="avatar.png", content=b"not-a-real-image")
    top_id = _seed_ready_item(user_id=FAIL_USER.id, image_path=_GARMENT_TOP, category="top")

    app.dependency_overrides[get_current_user] = _override_user(FAIL_USER)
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

    final = _poll_visualize(body["job_id"], FAIL_USER, timeout_seconds=60)
    assert final["status"] == "failed"
    assert final["error_message"]
