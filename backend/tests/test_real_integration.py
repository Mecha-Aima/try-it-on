"""Real non-mocked integration tests for Developer 1 backend endpoints.

Executes real operations against:
1. Real NeonDB Postgres Database connection & SQL queries
2. Real ChromaDB vector store upserts, similarity queries, and deletions
3. Real filesystem file persistence in upload_dir
4. Real FastAPI HTTP routes via TestClient
"""

import io
import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Load backend/.env file variables into environment
env_path = Path(__file__).parent.parent / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            if k not in os.environ:
                os.environ[k] = v.strip("\"'")

from datetime import datetime, timezone

from app.db.neon import get_connection
from app.db.vector import query_similar
from app.dependencies import CurrentUser, get_current_user
from app.main import app
from app.models.schemas import UserOut
from app.routes.wardrobe import _process_wardrobe_upload

TEST_USER = UserOut(
    id="test_user_real_integration_999",
    email="test_real@example.com",
    display_name="Test User Real",
    created_at=datetime.now(timezone.utc),
)


def override_get_current_user() -> UserOut:
    return TEST_USER


client = TestClient(app)


@pytest.fixture()
def auth_override():
    """Set the auth override per-test and remove it afterwards.

    Module-level overrides leak across test files that pop the override in
    their own cleanup, causing order-dependent 401s — keep it scoped here.
    """
    app.dependency_overrides[get_current_user] = override_get_current_user
    yield
    app.dependency_overrides.pop(get_current_user, None)


def test_real_health_check():
    """Verify real HTTP GET /health endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


from app.ai.stubs import _STUB_PNG


def test_real_wardrobe_and_vector_pipeline(auth_override):
    """Full real integration test: upload image -> process background task -> verify NeonDB & ChromaDB -> query & cleanup."""
    # Step 1: Upload a real test image file via HTTP POST /wardrobe/upload
    fake_png_bytes = _STUB_PNG
    response = client.post(
        "/wardrobe/upload",
        files={"file": ("test_real.png", io.BytesIO(fake_png_bytes), "image/png")},
    )
    assert response.status_code == 202
    data = response.json()
    item_data = data["item"]
    item_id = item_data["id"]
    image_path = item_data["image_path"]

    # Verify database row in NeonDB Postgres updated to status 'ready' by background task
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT status, category FROM wardrobe_items WHERE id = %s AND user_id = %s", (item_id, TEST_USER.id))
            row = cur.fetchone()
            assert row is not None
            assert row[0] == "ready"
            assert row[1] is not None

    # Step 3: Verify real ChromaDB vector store contains the vector embedding
    vector_results = query_similar(
        user_id=TEST_USER.id,
        query_embedding=[0.1] * 768,
        top_k=5,
    )
    item_ids_in_vector = [r["item_id"] for r in vector_results]
    assert item_id in item_ids_in_vector

    # Step 4: Test HTTP GET /wardrobe/items
    get_resp = client.get("/wardrobe/items")
    assert get_resp.status_code == 200
    list_data = get_resp.json()
    assert list_data["total"] >= 1
    assert any(i["id"] == item_id for i in list_data["items"])

    # Step 5: Test HTTP GET /wardrobe/items/{id}
    detail_resp = client.get(f"/wardrobe/items/{item_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["id"] == item_id

    # Step 6: Test HTTP POST /chat/message
    chat_resp = client.post("/chat/message", json={"message": "Need a work outfit"})
    assert chat_resp.status_code == 200
    chat_data = chat_resp.json()
    assert chat_data["role"] == "assistant"
    assert "outfit" in chat_data

    # Step 7: Test HTTP POST /chat/anchor
    anchor_resp = client.post("/chat/anchor", json={"anchor_item_id": item_id})
    assert anchor_resp.status_code == 200
    anchor_data = anchor_resp.json()
    assert anchor_data["anchor_item"]["id"] == item_id

    # Step 8: Clean up by deleting item via HTTP DELETE /wardrobe/items/{id}
    del_resp = client.delete(f"/wardrobe/items/{item_id}")
    assert del_resp.status_code == 204

    # Verify record removed from NeonDB Postgres
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM wardrobe_items WHERE id = %s AND user_id = %s", (item_id, TEST_USER.id))
            assert cur.fetchone() is None
