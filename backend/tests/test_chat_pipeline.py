"""Unit and integration tests for chat recommendation, item-anchored matching, and persistence."""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from app.models.schemas import (
    AnchorMatchRequest,
    ChatMessageRequest,
    GarmentCategory,
)
from app.routes.chat import _complementary_categories, anchor_match, send_message


def test_complementary_categories():
    """Verify category mapping rules for item-anchored matching."""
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


@patch("app.routes.chat.get_connection")
@patch("app.routes.chat.query_similar")
def test_send_message_with_empty_wardrobe(mock_query, mock_get_conn):
    """Test send_message fallback when wardrobe is empty."""
    mock_query.return_value = []

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_get_conn.return_value = mock_conn

    user = MagicMock(id="user_test_chat")
    req = ChatMessageRequest(message="Help me dress for work")

    res = send_message(req, user)

    assert res.role == "assistant"
    assert res.outfit is not None
    assert len(res.outfit.items) >= 2
    # Verify chat history rows inserted
    assert mock_cur.execute.call_count == 2


@patch("app.routes.chat.get_connection")
@patch("app.routes.chat.query_similar")
def test_send_message_with_wardrobe_items(mock_query, mock_get_conn):
    """Test send_message outfit selection when user has wardrobe items."""
    item_id = str(uuid.uuid4())
    mock_query.return_value = [
        {
            "item_id": item_id,
            "category": "top",
            "occasion_tags": ["work"],
            "color": "white",
        }
    ]

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_get_conn.return_value = mock_conn

    # Mock DB SELECT query returning wardrobe item info
    mock_cur.fetchall.return_value = [
        {
            "id": item_id,
            "image_path": "/uploads/user/top.png",
            "category": "top",
        }
    ]

    user = MagicMock(id="user_test_chat")
    req = ChatMessageRequest(message="Need an outfit for work")

    res = send_message(req, user)

    assert res.role == "assistant"
    assert res.outfit is not None
    assert len(res.outfit.items) >= 1


@patch("app.routes.chat.get_connection")
@patch("app.routes.chat.query_similar")
def test_anchor_match_success(mock_query, mock_get_conn):
    """Test anchor matching finds complementary items for a skirt anchor."""
    anchor_id = uuid.uuid4()
    match_id = uuid.uuid4()
    user_id = "user_anchor_123"

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_get_conn.return_value = mock_conn

    # First fetch for anchor item, second fetch for matching items
    mock_cur.fetchone.return_value = {
        "id": str(anchor_id),
        "user_id": user_id,
        "image_path": "/uploads/user/skirt.png",
        "status": "ready",
        "category": "bottom",
        "occasion_tags": ["party"],
        "color": "red",
        "embedding_id": str(anchor_id),
        "created_at": "2026-08-05T12:00:00Z",
    }
    mock_cur.fetchall.return_value = [
        {
            "id": str(match_id),
            "user_id": user_id,
            "image_path": "/uploads/user/blouse.png",
            "status": "ready",
            "category": "top",
            "occasion_tags": ["party"],
            "color": "white",
            "embedding_id": str(match_id),
            "created_at": "2026-08-05T12:00:00Z",
        }
    ]

    mock_query.return_value = [
        {
            "item_id": str(match_id),
            "category": "top",
            "occasion_tags": ["party"],
            "color": "white",
        }
    ]

    user = MagicMock(id=user_id)
    req = AnchorMatchRequest(anchor_item_id=anchor_id)

    res = anchor_match(req, user)

    assert str(res.anchor_item.id) == str(anchor_id)
    assert len(res.matches) >= 1
