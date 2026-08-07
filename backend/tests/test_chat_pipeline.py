"""Real (non-mocked) end-to-end tests for the Phase 2 chat pipeline.

Covers the three required scenarios against live infrastructure:
  1. Full-outfit recommendation  (POST /chat/message with a stocked wardrobe)
  2. Item-anchored matching      (POST /chat/anchor)
  3. No-match case               (POST /chat/message with an empty wardrobe)

Uses the real NeonDB Postgres, the real ChromaDB store, and the real AI service
singletons (VLM + local Marqo-FashionSigLIP text encoder), via FastAPI TestClient.
Requires backend/.env (DATABASE_URL, HF_TOKEN) and network access.
"""

import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Load backend/.env into the environment (same pattern as test_real_integration.py)
_env_path = Path(__file__).parent.parent / ".env"
if _env_path.exists():
    for _line in _env_path.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            if _k not in os.environ:
                os.environ[_k] = _v.strip().strip('"').strip("'")

from app.db.neon import get_connection
from app.db.vector import query_similar, upsert_item
from app.dependencies import get_current_user
from app.main import app
from app.models.schemas import UserOut
from app.routes.chat import _complementary_categories
from app.models.schemas import GarmentCategory

TEST_USER = UserOut(
    id="test_user_chat_pipeline_e2e",
    email="chat_e2e@example.com",
    display_name="Chat E2E",
    created_at=datetime.now(timezone.utc),
)

EMPTY_USER = UserOut(
    id="test_user_chat_pipeline_empty",
    email="chat_empty@example.com",
    display_name="Chat Empty",
    created_at=datetime.now(timezone.utc),
)


def _override_user(user: UserOut):
    def _dep() -> UserOut:
        return user
    return _dep


client = TestClient(app)


def _unit_vec(seed: float) -> list[float]:
    raw = [seed + i * 0.0005 for i in range(768)]
    norm = sum(v * v for v in raw) ** 0.5
    return [v / norm for v in raw]


@pytest.fixture()
def stocked_wardrobe():
    """Insert 3 real wardrobe rows + embeddings for TEST_USER; clean up after.

    Cleans any leftover rows/vectors from prior crashed runs first, then blocks
    until the ChromaDB index actually serves the new embeddings (separate
    PersistentClient instances can lag), so the route's query sees them.
    """
    # Purge leftovers from earlier crashed runs for this user
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM wardrobe_items WHERE user_id = %s", (TEST_USER.id,))
            cur.execute("DELETE FROM chat_messages WHERE user_id = %s", (TEST_USER.id,))
        conn.commit()
    _purge_vectors_for_user(TEST_USER.id)

    items = [
        ("top", ["work", "casual"], "white", 0.10),
        ("bottom", ["work", "formal"], "navy blue", 0.20),
        ("shoes", ["casual"], "black", 0.30),
    ]
    ids: list[str] = []
    with get_connection() as conn:
        with conn.cursor() as cur:
            for category, occasions, color, seed in items:
                item_id = str(uuid.uuid4())
                ids.append(item_id)
                cur.execute(
                    "INSERT INTO wardrobe_items "
                    "(id, user_id, image_path, status, category, occasion_tags, color, embedding_id, created_at) "
                    "VALUES (%s, %s, %s, 'ready', %s, %s, %s, %s, %s)",
                    (
                        item_id,
                        TEST_USER.id,
                        f"/uploads/{TEST_USER.id}/{item_id}.jpg",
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

    # Wait until a fresh query client can see the fixture items (index visibility)
    deadline = time.time() + 10
    while time.time() < deadline:
        hits = query_similar(
            user_id=TEST_USER.id,
            query_embedding=_unit_vec(0.10),
            top_k=20,
        )
        if set(ids).issubset({h["item_id"] for h in hits}):
            break
        time.sleep(0.25)
    else:
        pytest.fail("ChromaDB index never surfaced fixture embeddings within 10s")

    yield ids

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM wardrobe_items WHERE user_id = %s", (TEST_USER.id,))
            cur.execute("DELETE FROM chat_messages WHERE user_id IN (%s, %s)", (TEST_USER.id, EMPTY_USER.id))
            cur.execute("DELETE FROM chat_threads WHERE user_id IN (%s, %s)", (TEST_USER.id, EMPTY_USER.id))
        conn.commit()
    _purge_vectors_for_user(TEST_USER.id)


def test_chat_threads_crud_e2e(stocked_wardrobe):
    """Verify creating, listing, reading, and deleting chat threads via API."""
    app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
    try:
        # Create thread
        res = client.post("/chat/threads")
        assert res.status_code == 201
        t_data = res.json()
        thread_id = t_data["id"]
        assert t_data["title"] == "New Styling Chat"

        # List threads
        res_list = client.get("/chat/threads")
        assert res_list.status_code == 200
        threads = res_list.json()["threads"]
        assert any(t["id"] == thread_id for t in threads)

        # Send message in thread
        res_msg = client.post("/chat/message", json={"message": "Suggest a work outfit", "thread_id": thread_id})
        assert res_msg.status_code == 200
        assert res_msg.json()["thread_id"] == thread_id

        # Get thread details with history
        res_detail = client.get(f"/chat/threads/{thread_id}")
        assert res_detail.status_code == 200
        detail = res_detail.json()
        assert len(detail["messages"]) >= 2  # user + assistant

        # Delete thread
        res_del = client.delete(f"/chat/threads/{thread_id}")
        assert res_del.status_code == 204

        # Confirm deleted
        res_404 = client.get(f"/chat/threads/{thread_id}")
        assert res_404.status_code == 404
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_casual_chat_vlm_agent_e2e(stocked_wardrobe):
    """Casual question -> action='chat' -> text-only response without outfit recommendation."""
    app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
    try:
        response = client.post("/chat/message", json={"message": "Hi, what colors go best with olive green pants?"})
        assert response.status_code == 200
        data = response.json()
        assert data["role"] == "assistant"
        assert data["outfit"] is None
        assert data["text"] is not None and len(data["text"]) > 0
    finally:
        app.dependency_overrides.pop(get_current_user, None)



def _purge_vectors_for_user(user_id: str) -> None:
    """Delete all ChromaDB documents owned by a user (metadata-filtered)."""
    from app.db.vector import _get_collection

    collection = _get_collection()
    existing = collection.get(where={"user_id": {"$eq": user_id}})
    if existing.get("ids"):
        collection.delete(ids=existing["ids"])


# ── Pure route helper ───────────────────────────────────────────────────────────


def test_complementary_categories():
    top_comp = _complementary_categories(GarmentCategory.top)
    assert GarmentCategory.bottom in top_comp
    assert GarmentCategory.shoes in top_comp

    dress_comp = _complementary_categories(GarmentCategory.dress)
    assert GarmentCategory.bottom not in dress_comp
    assert GarmentCategory.top not in dress_comp
    assert GarmentCategory.shoes in dress_comp

    none_comp = _complementary_categories(None)
    assert GarmentCategory.top in none_comp
    assert GarmentCategory.bottom in none_comp


# ── E2E case 1: full-outfit recommendation ──────────────────────────────────────


def test_full_outfit_recommendation_e2e(stocked_wardrobe):
    """Real POST /chat/message → VLM → text embedding → vector search → selector → outfit."""
    app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
    try:
        response = client.post("/chat/message", json={"message": "Help me dress for work"})
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "assistant"
    assert data["outfit"] is not None, f"expected outfit, got text-only: {data.get('text')}"
    assert 1 <= len(data["outfit"]["items"]) <= 4
    categories = [i["category"] for i in data["outfit"]["items"]]
    assert len(categories) == len(set(categories)), "no duplicate category slots"
    assert not ("dress" in categories and ("top" in categories or "bottom" in categories))
    for item in data["outfit"]["items"]:
        assert item["item_id"] in stocked_wardrobe
        assert item["image_path"].startswith("/uploads/")

    # Both sides of the exchange persisted to the real chat_messages table
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT role, content FROM chat_messages WHERE user_id = %s ORDER BY created_at",
                (TEST_USER.id,),
            )
            rows = cur.fetchall()
    roles = [r[0] for r in rows]
    assert "user" in roles and "assistant" in roles


# ── E2E case 2: item-anchored matching ──────────────────────────────────────────


def test_item_anchored_matching_e2e(stocked_wardrobe):
    """Real POST /chat/anchor — bottom anchor must not return another bottom."""
    bottom_id = stocked_wardrobe[1]  # the 'bottom' fixture item

    app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
    try:
        response = client.post("/chat/anchor", json={"anchor_item_id": bottom_id})
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    data = response.json()
    assert data["anchor_item"]["id"] == bottom_id
    match_categories = {m["category"] for m in data["matches"]}
    assert "bottom" not in match_categories, "anchor category must be excluded from matches"
    for match in data["matches"]:
        assert match["id"] != bottom_id


def test_anchor_match_404_for_unknown_item():
    app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
    try:
        response = client.post("/chat/anchor", json={"anchor_item_id": str(uuid.uuid4())})
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 404


# ── E2E case 3: no-match ────────────────────────────────────────────────────────


def test_no_match_returns_null_outfit_with_text():
    """Empty wardrobe → outfit is null, text explains, exchange persisted."""
    app.dependency_overrides[get_current_user] = _override_user(EMPTY_USER)
    try:
        response = client.post("/chat/message", json={"message": "Suggest a party outfit"})
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    data = response.json()
    assert data["outfit"] is None
    assert data["text"] and "wardrobe" in data["text"]

    # Cleanup the persisted exchange
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM chat_messages WHERE user_id = %s", (EMPTY_USER.id,)
            )
        conn.commit()


def test_upload_chat_attachment_e2e():
    """Verify uploading an image attachment via POST /chat/upload-attachment."""
    app.dependency_overrides[get_current_user] = _override_user(TEST_USER)
    try:
        from app.ai.stubs import _STUB_PNG
        response = client.post(
            "/chat/upload-attachment",
            files={"file": ("test_shirt.png", _STUB_PNG, "image/png")},
        )
        assert response.status_code == 201
        data = response.json()
        assert "attachment_image_path" in data
        assert data["attachment_image_path"].startswith(f"/uploads/chat_attachments/{TEST_USER.id}/")
    finally:
        app.dependency_overrides.pop(get_current_user, None)
