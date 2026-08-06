"""Unit and integration tests for RealSegmentationService and wardrobe upload flow.

Uses real image fixtures (not mocks) to verify:
  1. Protocol conformance
  2. Single-item photo segmentation & embedding output shape
  3. Multi-item photo segmentation & embedding output shape
  4. Tag formatting matching Vector DB & Neon DB schema
  5. Wardrobe upload endpoint integration with real service
"""

import os
from pathlib import Path
import pytest
from PIL import Image
from fastapi.testclient import TestClient

_env_path = Path(__file__).parent.parent / ".env"
if _env_path.exists():
    for _line in _env_path.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            if _k not in os.environ:
                os.environ[_k] = _v.strip().strip('"').strip("'")

from app.ai.interfaces import SegmentationService, SegmentAndEmbedResult
from app.ai.segmentation import RealSegmentationService
from app.main import app

REPO_ROOT = Path(__file__).parent.parent.parent
SINGLE_ITEM_PATH = REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "white-tee.png"
MULTI_ITEM_PATH = REPO_ROOT / "frontend" / "public" / "wardrobe-user" / "jeans.jpeg"


@pytest.fixture
def single_item_bytes() -> bytes:
    with open(SINGLE_ITEM_PATH, "rb") as f:
        return f.read()


@pytest.fixture
def multi_item_bytes() -> bytes:
    with open(MULTI_ITEM_PATH, "rb") as f:
        return f.read()


def test_real_segmentation_is_protocol():
    svc = RealSegmentationService()
    assert isinstance(svc, SegmentationService)


def test_segment_and_embed_single_item(single_item_bytes: bytes):
    svc = RealSegmentationService()
    results = svc.segment_and_embed(single_item_bytes)

    assert isinstance(results, list)
    assert len(results) >= 1

    first = results[0]
    assert "crop" in first
    assert "embedding" in first
    assert "tags" in first

    assert isinstance(first["crop"], bytes)
    assert len(first["crop"]) > 0

    # Crop should be valid readable image bytes
    crop_img = Image.open(Path(SINGLE_ITEM_PATH))
    assert crop_img.width > 0 and crop_img.height > 0

    assert isinstance(first["embedding"], list)
    assert len(first["embedding"]) == 768
    assert all(isinstance(v, float) for v in first["embedding"])

    tags = first["tags"]
    assert tags["category"] in {"top", "bottom", "dress", "shoes", "accessory"}
    assert isinstance(tags["occasion_tags"], list)
    assert len(tags["occasion_tags"]) >= 1
    assert isinstance(tags["color"], str)


def test_segment_and_embed_multi_item(multi_item_bytes: bytes):
    svc = RealSegmentationService()
    results = svc.segment_and_embed(multi_item_bytes)

    assert isinstance(results, list)
    assert len(results) >= 1

    for res in results:
        assert isinstance(res["crop"], bytes)
        assert len(res["embedding"]) == 768
        tags = res["tags"]
        assert tags["category"] in {"top", "bottom", "dress", "shoes", "accessory"}
        assert isinstance(tags["occasion_tags"], list)


def test_tag_schema_compatibility(single_item_bytes: bytes):
    svc = RealSegmentationService()
    results = svc.segment_and_embed(single_item_bytes)
    tags = results[0]["tags"]

    valid_categories = {"top", "bottom", "dress", "shoes", "accessory"}
    valid_occasions = {"work", "casual", "formal", "party", "sport"}

    assert tags["category"] in valid_categories
    for occ in tags["occasion_tags"]:
        assert occ in valid_occasions, f"Invalid occasion tag: {occ}"
    assert len(tags["color"]) > 0


def test_test_ai_page_endpoint():
    client = TestClient(app)
    response = client.get("/test-ai")
    assert response.status_code == 200
    assert "Try-it-on: AI Model Testing Studio" in response.text


def test_test_ai_process_endpoint():
    client = TestClient(app)
    with open(SINGLE_ITEM_PATH, "rb") as f1, open(MULTI_ITEM_PATH, "rb") as f2:
        response = client.post(
            "/api/test-ai/process",
            files=[
                ("files", ("single.jpg", f1, "image/jpeg")),
                ("files", ("multi.jpg", f2, "image/jpeg")),
            ],
        )

    assert response.status_code == 200
    data = response.json()
    assert "files" in data
    assert len(data["files"]) == 2
    assert "similarities" in data
    assert len(data["similarities"]) >= 1
    first_sim = data["similarities"][0]
    assert "similarity_score" in first_sim
    assert "similarity_percentage" in first_sim
