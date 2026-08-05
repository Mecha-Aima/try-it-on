"""Tests verifying each stub AI service returns data matching its declared shape.

These tests run without any DB or external network access.
They are the Phase 0 definition-of-done for the stub layer:
if these pass, the orchestration code can depend on the stubs unconditionally.
"""

import struct
import zlib

import pytest

from app.ai.interfaces import (
    EnhancedPrompt,
    OutfitCandidate,
    SegmentAndEmbedResult,
    SegmentationService,
    OutfitSelectorService,
    PromptEnhancerService,
    TryOnService,
)
from app.ai.stubs import (
    StubSegmentationService,
    StubOutfitSelectorService,
    StubPromptEnhancerService,
    StubTryOnService,
    _STUB_EMBEDDING_DIM,
)

# ── Protocol conformance ────────────────────────────────────────────────────────


def test_stub_segmentation_is_protocol():
    assert isinstance(StubSegmentationService(), SegmentationService)


def test_stub_selector_is_protocol():
    assert isinstance(StubOutfitSelectorService(), OutfitSelectorService)


def test_stub_enhancer_is_protocol():
    assert isinstance(StubPromptEnhancerService(), PromptEnhancerService)


def test_stub_tryon_is_protocol():
    assert isinstance(StubTryOnService(), TryOnService)


# ── segment_and_embed return shape ──────────────────────────────────────────────


def test_segment_and_embed_returns_list():
    svc = StubSegmentationService()
    result = svc.segment_and_embed(b"fake-image-data")
    assert isinstance(result, list)
    assert len(result) >= 1


def test_segment_and_embed_result_keys():
    svc = StubSegmentationService()
    for item in svc.segment_and_embed(b"x"):
        assert "crop" in item
        assert "embedding" in item
        assert "tags" in item


def test_segment_and_embed_crop_is_bytes():
    svc = StubSegmentationService()
    for item in svc.segment_and_embed(b"x"):
        assert isinstance(item["crop"], bytes)
        assert len(item["crop"]) > 0


def test_segment_and_embed_embedding_shape():
    svc = StubSegmentationService()
    for item in svc.segment_and_embed(b"x"):
        emb = item["embedding"]
        assert isinstance(emb, list)
        assert len(emb) == _STUB_EMBEDDING_DIM
        assert all(isinstance(v, float) for v in emb)


def test_segment_and_embed_tags_shape():
    svc = StubSegmentationService()
    valid_categories = {"top", "bottom", "dress", "shoes", "accessory"}
    valid_occasions = {"work", "casual", "formal", "party", "sport"}
    for item in svc.segment_and_embed(b"x"):
        tags = item["tags"]
        assert "category" in tags
        assert "occasion_tags" in tags
        assert "color" in tags
        assert tags["category"] in valid_categories
        assert isinstance(tags["occasion_tags"], list)
        for occ in tags["occasion_tags"]:
            assert occ in valid_occasions
        assert isinstance(tags["color"], str)


# ── select_outfit return shape ──────────────────────────────────────────────────


def _make_candidates(categories: list[str]) -> list[OutfitCandidate]:
    return [
        OutfitCandidate(
            item_id=f"item-{i}",
            image_path=f"/img/{i}.jpg",
            category=cat,
            embedding=[0.1] * _STUB_EMBEDDING_DIM,
            occasion_tags=["casual"],
        )
        for i, cat in enumerate(categories)
    ]


def test_select_outfit_returns_list():
    svc = StubOutfitSelectorService()
    result = svc.select_outfit(_make_candidates(["top", "bottom"]), [0.1] * _STUB_EMBEDDING_DIM)
    assert isinstance(result, list)


def test_select_outfit_max_four_items():
    svc = StubOutfitSelectorService()
    candidates = _make_candidates(["top", "bottom", "shoes", "accessory", "top", "bottom"])
    result = svc.select_outfit(candidates, [0.1] * _STUB_EMBEDDING_DIM)
    assert len(result) <= 4


def test_select_outfit_no_duplicate_categories():
    svc = StubOutfitSelectorService()
    candidates = _make_candidates(["top", "top", "bottom", "shoes"])
    result = svc.select_outfit(candidates, [0.1] * _STUB_EMBEDDING_DIM)
    categories = [r["category"] for r in result]
    assert len(categories) == len(set(categories)), "Duplicate categories in outfit"


def test_select_outfit_dress_excludes_top_and_bottom():
    svc = StubOutfitSelectorService()
    candidates = _make_candidates(["dress", "top", "bottom", "shoes"])
    result = svc.select_outfit(candidates, [0.1] * _STUB_EMBEDDING_DIM)
    categories = {r["category"] for r in result}
    assert "dress" in categories
    assert "top" not in categories
    assert "bottom" not in categories


def test_select_outfit_empty_candidates():
    svc = StubOutfitSelectorService()
    result = svc.select_outfit([], [0.1] * _STUB_EMBEDDING_DIM)
    assert result == []


def test_select_outfit_candidate_keys():
    svc = StubOutfitSelectorService()
    result = svc.select_outfit(_make_candidates(["top", "bottom"]), [0.1] * _STUB_EMBEDDING_DIM)
    for item in result:
        assert "item_id" in item
        assert "image_path" in item
        assert "category" in item
        assert "embedding" in item
        assert "occasion_tags" in item


# ── enhance_prompt return shape ─────────────────────────────────────────────────


def test_enhance_prompt_returns_dict():
    svc = StubPromptEnhancerService()
    result = svc.enhance_prompt("help me dress for work")
    assert isinstance(result, dict)


def test_enhance_prompt_required_keys():
    svc = StubPromptEnhancerService()
    result = svc.enhance_prompt("casual weekend outfit")
    assert "search_query" in result
    assert "intent" in result
    assert "constraints" in result


def test_enhance_prompt_intent_values():
    svc = StubPromptEnhancerService()
    valid_intents = {"full_outfit", "anchor_match"}
    assert svc.enhance_prompt("dress for work")["intent"] in valid_intents
    assert svc.enhance_prompt("what goes with this top")["intent"] in valid_intents


def test_enhance_prompt_work_keyword():
    svc = StubPromptEnhancerService()
    result = svc.enhance_prompt("I need something for the office")
    assert result["intent"] == "full_outfit"
    occasions = result["constraints"].get("occasions", [])
    assert "work" in occasions


def test_enhance_prompt_anchor_intent():
    svc = StubPromptEnhancerService()
    result = svc.enhance_prompt("what goes with my blue jeans")
    assert result["intent"] == "anchor_match"


def test_enhance_prompt_search_query_is_string():
    svc = StubPromptEnhancerService()
    result = svc.enhance_prompt("party dress")
    assert isinstance(result["search_query"], str)
    assert len(result["search_query"]) > 0


# ── generate_tryon return shape ─────────────────────────────────────────────────


def test_generate_tryon_returns_bytes():
    svc = StubTryOnService()
    result = svc.generate_tryon(b"avatar", [b"outfit1"])
    assert isinstance(result, bytes)


def test_generate_tryon_result_is_valid_png():
    svc = StubTryOnService()
    result = svc.generate_tryon(b"avatar", [b"top", b"bottom"])
    # PNG magic bytes
    assert result[:8] == b"\x89PNG\r\n\x1a\n", "Result is not a valid PNG file"


def test_generate_tryon_multiple_outfit_images():
    svc = StubTryOnService()
    # Should not raise regardless of input count (1–4 items)
    for count in range(1, 5):
        result = svc.generate_tryon(b"avatar", [b"img"] * count)
        assert isinstance(result, bytes)
        assert len(result) > 0
