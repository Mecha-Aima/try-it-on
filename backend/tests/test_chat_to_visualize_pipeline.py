"""Real end-to-end proof for the Group C chat -> visualize handoff."""

from __future__ import annotations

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
from app.db.neon import get_connection
from app.db.vector import query_similar, upsert_item
from app.dependencies import get_current_user
from app.main import app
from app.models.schemas import UserOut

_REPO_ROOT = Path(__file__).parent.parent.parent
_TOP_IMAGE = _REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "white-tee.png"
_BOTTOM_IMAGE = _REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "jeans.jpeg"
_SHOES_IMAGE = _REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "loafers.png"
_MIGRATION_SQL = (Path(__file__).parent.parent / "app" / "db" / "migrations" / "003_visualize_jobs.sql").read_text()
_PERSON_FIXTURE_URL = "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=900&h=1400&fit=crop&auto=format"

TEST_USER = UserOut(
    id="test_user_group_c_pipeline",
    email="group_c_pipeline@example.com",
    display_name="Group C Pipeline",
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
        return _TOP_IMAGE.read_bytes()


def _unit_vec(seed: float) -> list[float]:
    raw = [seed + i * 0.0005 for i in range(768)]
    norm = sum(value * value for value in raw) ** 0.5
    return [value / norm for value in raw]


def _purge_vectors_for_user(user_id: str) -> None:
    from app.db.vector import _get_collection

    collection = _get_collection()
    existing = collection.get(where={"user_id": {"$eq": user_id}})
    if existing.get("ids"):
        collection.delete(ids=existing["ids"])


def _cleanup_user() -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM visualize_jobs WHERE user_id = %s", (TEST_USER.id,))
            cur.execute("DELETE FROM avatars WHERE user_id = %s", (TEST_USER.id,))
            cur.execute("DELETE FROM wardrobe_items WHERE user_id = %s", (TEST_USER.id,))
            cur.execute("DELETE FROM chat_messages WHERE user_id = %s", (TEST_USER.id,))
        conn.commit()
    _purge_vectors_for_user(TEST_USER.id)


def _seed_ready_item(*, image_path: Path, category: str, occasions: list[str], color: str, seed: float) -> str:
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
                    occasions,
                    color,
                    item_id,
                    datetime.now(timezone.utc),
                ),
            )
            upsert_item(
                user_id=TEST_USER.id,
                item_id=item_id,
                embedding=_unit_vec(seed),
                category=category,
                occasion_tags=occasions,
                color=color,
            )
        conn.commit()
    return item_id


def _upload_avatar() -> str:
    app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
    try:
        response = client.post(
            "/avatar",
            files={"file": ("avatar.png", io.BytesIO(_person_fixture_bytes()), "image/png")},
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 201, response.text
    return response.json()["id"]


def _poll_visualize(job_id: str, *, timeout_seconds: int = 240) -> dict:
    deadline = time.time() + timeout_seconds
    app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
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


def _skip_if_external_unavailable(message: str | None) -> None:
    lowered = (message or "").lower()
    if any(token in lowered for token in ("503", "429", "timeout", "queue", "space", "network", "connection")):
        pytest.skip(f"External service unavailable during live pipeline test: {message}")


def test_chat_recommendation_can_flow_directly_into_visualize():
    _apply_visualize_migration()
    _cleanup_user()
    try:
        seeded_ids = [
            _seed_ready_item(image_path=_TOP_IMAGE, category="top", occasions=["work", "casual"], color="white", seed=0.10),
            _seed_ready_item(image_path=_BOTTOM_IMAGE, category="bottom", occasions=["work", "formal"], color="blue", seed=0.20),
            _seed_ready_item(image_path=_SHOES_IMAGE, category="shoes", occasions=["work", "formal"], color="brown", seed=0.30),
        ]

        deadline = time.time() + 10
        while time.time() < deadline:
            hits = query_similar(user_id=TEST_USER.id, query_embedding=_unit_vec(0.10), top_k=20)
            if set(seeded_ids).issubset({hit["item_id"] for hit in hits}):
                break
            time.sleep(0.25)
        else:
            pytest.fail("ChromaDB index never surfaced the Group C fixture embeddings within 10s")

        avatar_id = _upload_avatar()

        app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
        try:
            chat_response = client.post("/chat/message", json={"message": "Help me dress for work"})
        finally:
            app.dependency_overrides.pop(get_current_user, None)

        if chat_response.status_code >= 500:
            _skip_if_external_unavailable(chat_response.text)
        assert chat_response.status_code == 200, chat_response.text

        chat_data = chat_response.json()
        if chat_data["outfit"] is None:
            pytest.fail(f"Expected a real outfit recommendation, got text-only response: {chat_data.get('text')}")

        outfit_item_ids = [item["item_id"] for item in chat_data["outfit"]["items"]]
        assert outfit_item_ids, "expected non-empty outfit recommendation"

        app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
        try:
            visualize_response = client.post(
                "/visualize",
                json={"avatar_id": avatar_id, "outfit_item_ids": outfit_item_ids},
            )
        finally:
            app.dependency_overrides.pop(get_current_user, None)

        assert visualize_response.status_code == 202, visualize_response.text
        visualize_data = visualize_response.json()
        assert visualize_data["status"] == "processing"

        final = _poll_visualize(visualize_data["job_id"])
        if final["status"] == "failed":
            _skip_if_external_unavailable(final.get("error_message"))
        assert final["status"] == "complete", final
        assert final["result_image_path"].startswith("http") or Path(settings.upload_dir, "results", TEST_USER.id, f'{visualize_data["job_id"]}.png').exists()
    finally:
        _cleanup_user()
