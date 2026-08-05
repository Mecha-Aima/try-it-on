"""Tests for the wardrobe ingestion pipeline, async background worker, and retry resilience."""

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from app.ai.resilience import call_with_retry
from app.models.schemas import (
    GarmentCategory,
    OccasionTag,
    ProcessingStatus,
    WardrobeItemUpdateRequest,
)
from app.routes.wardrobe import _mark_item_failed, _process_wardrobe_upload, update_item
from fastapi import HTTPException


def test_call_with_retry_success():
    """Verify call_with_retry returns result immediately on first try."""
    func = MagicMock(return_value="ok")
    res = call_with_retry(func, "arg1", max_retries=3)
    assert res == "ok"
    assert func.call_count == 1


def test_call_with_retry_recovers_after_failure():
    """Verify call_with_retry retries upon exception and returns result when successful."""
    func = MagicMock(side_effect=[ValueError("rate limit"), "success"])
    res = call_with_retry(func, max_retries=3, initial_delay=0.01)
    assert res == "success"
    assert func.call_count == 2


def test_call_with_retry_raises_after_max_retries():
    """Verify call_with_retry raises exception after max retries exceeded."""
    func = MagicMock(side_effect=RuntimeError("HF API down"))
    with pytest.raises(RuntimeError, match="HF API down"):
        call_with_retry(func, max_retries=2, initial_delay=0.01)
    assert func.call_count == 2


@patch("app.routes.wardrobe.upsert_item")
@patch("app.routes.wardrobe.get_connection")
@patch("app.routes.wardrobe.segmentation_service")
def test_process_wardrobe_upload_single_garment(mock_seg, mock_get_conn, mock_upsert, tmp_path):
    """Test _process_wardrobe_upload handles single detected garment correctly."""
    item_id = uuid.uuid4()
    user_id = "user_test_123"
    img_file = tmp_path / f"{item_id}.jpg"
    img_file.write_bytes(b"dummy_image_data")

    # Mock segmentation service returning 1 garment
    mock_seg.segment_and_embed.return_value = [
        {
            "crop": b"crop_bytes",
            "embedding": [0.1] * 512,
            "tags": {
                "category": "top",
                "occasion_tags": ["casual", "work"],
                "color": "blue",
            },
        }
    ]

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_get_conn.return_value = mock_conn

    _process_wardrobe_upload(item_id, user_id, str(img_file), b"dummy_image_data")

    # Verify vector store upsert called
    mock_upsert.assert_called_once()
    assert mock_upsert.call_args[1]["item_id"] == str(item_id)
    assert mock_upsert.call_args[1]["category"] == "top"

    # Verify DB update query executed
    mock_cur.execute.assert_called_once()
    query, params = mock_cur.execute.call_args[0]
    assert "UPDATE wardrobe_items" in query
    assert params[0] == ProcessingStatus.ready.value


@patch("app.routes.wardrobe.upsert_item")
@patch("app.routes.wardrobe.get_connection")
@patch("app.routes.wardrobe.segmentation_service")
def test_process_wardrobe_upload_multi_garments(mock_seg, mock_get_conn, mock_upsert, tmp_path):
    """Test _process_wardrobe_upload creates child items for multi-garment results."""
    item_id = uuid.uuid4()
    user_id = "user_test_456"
    img_file = tmp_path / f"{item_id}.jpg"
    img_file.write_bytes(b"flatlay_image")

    # Mock 2 garments detected in 1 upload
    mock_seg.segment_and_embed.return_value = [
        {
            "crop": b"top_crop",
            "embedding": [0.1] * 512,
            "tags": {"category": "top", "occasion_tags": ["work"], "color": "white"},
        },
        {
            "crop": b"bottom_crop",
            "embedding": [0.2] * 512,
            "tags": {"category": "bottom", "occasion_tags": ["work"], "color": "black"},
        },
    ]

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_get_conn.return_value = mock_conn

    _process_wardrobe_upload(item_id, user_id, str(img_file), b"flatlay_image")

    # Verify upsert called for both top and bottom
    assert mock_upsert.call_count == 2
    # Verify execute called twice: 1 UPDATE for parent item, 1 INSERT for child item
    assert mock_cur.execute.call_count == 2


@patch("app.routes.wardrobe.get_connection")
def test_update_item_manual_override(mock_get_conn):
    """PATCH should override category/color and let a fetchone RETURNING row map back."""
    item_id = uuid.uuid4()
    user = MagicMock(id="user_test_override")

    returned_row = {
        "id": str(item_id),
        "user_id": user.id,
        "image_path": "/uploads/x.jpg",
        "status": "ready",
        "category": "bottom",
        "occasion_tags": ["formal"],
        "color": "black",
        "name": "Corrected Trousers",
        "material": "Wool",
        "season": "Winter",
        "embedding_id": str(item_id),
        "created_at": datetime.now(timezone.utc),
    }

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_cur.fetchone.return_value = returned_row
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_get_conn.return_value = mock_conn

    payload = WardrobeItemUpdateRequest(
        category=GarmentCategory.bottom,
        occasion_tags=[OccasionTag.formal],
        color="black",
        name="Corrected Trousers",
        material="Wool",
        season="Winter",
    )

    result = update_item(item_id, payload, user)

    assert result.category == GarmentCategory.bottom
    assert result.name == "Corrected Trousers"
    assert result.material == "Wool"
    assert result.season == "Winter"

    # Verify the UPDATE query included all supplied fields
    query, params = mock_cur.execute.call_args[0]
    assert "UPDATE wardrobe_items" in query
    assert "category = %s" in query
    assert "name = %s" in query


def test_update_item_empty_payload_raises_400():
    """PATCH with no fields set should raise a 400 validation error."""
    item_id = uuid.uuid4()
    user = MagicMock(id="user_test_override")
    payload = WardrobeItemUpdateRequest()

    with pytest.raises(HTTPException) as exc_info:
        update_item(item_id, payload, user)

    assert exc_info.value.status_code == 400


@patch("app.routes.wardrobe.get_connection")
def test_update_item_not_found_raises_404(mock_get_conn):
    """PATCH on a nonexistent/foreign item should raise a 404."""
    item_id = uuid.uuid4()
    user = MagicMock(id="user_test_override")

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_cur.fetchone.return_value = None
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_get_conn.return_value = mock_conn

    payload = WardrobeItemUpdateRequest(name="Whatever")

    with pytest.raises(HTTPException) as exc_info:
        update_item(item_id, payload, user)

    assert exc_info.value.status_code == 404
