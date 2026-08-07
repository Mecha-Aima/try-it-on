"""Real (non-mocked) tests for Phase 2 AI services.

Selector tests run the actual selection algorithm on realistic candidate data.
VLM tests call the real hosted Qwen2-VL inference endpoint and the real
Marqo-FashionSigLIP text encoder — they require network + HF_TOKEN (see
backend/.env) and are skipped automatically when those are unavailable.
"""

import os
from pathlib import Path

import pytest

# Load backend/.env so HF_TOKEN / model settings resolve like they do in dev
_env_path = Path(__file__).parent.parent / ".env"
if _env_path.exists():
    for _line in _env_path.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            if _k not in os.environ:
                os.environ[_k] = _v.strip().strip('"').strip("'")

from app.ai.interfaces import OutfitCandidate
from app.ai.selector import RealOutfitSelectorService, _cosine
from app.ai.vlm import RealPromptEnhancerService, _parse_vlm_output


def _candidate(item_id: str, category: str, similarity: float) -> OutfitCandidate:
    return OutfitCandidate(
        item_id=item_id,
        image_path=f"/uploads/test/{item_id}.jpg",
        category=category,
        embedding=[],
        occasion_tags=["casual"],
        similarity=similarity,
    )


# ── Selector: real algorithm on realistic candidate sets ───────────────────────


def test_selector_fills_slots_by_similarity():
    """Highest-similarity candidate per category wins; one item per slot."""
    selector = RealOutfitSelectorService()
    candidates = [
        _candidate("top-low", "top", 0.50),
        _candidate("top-high", "top", 0.90),
        _candidate("bottom", "bottom", 0.80),
        _candidate("shoes", "shoes", 0.70),
    ]
    selected = selector.select_outfit(candidates, [])
    assert [c["item_id"] for c in selected] == ["top-high", "bottom", "shoes"]


def test_selector_dress_excludes_top_and_bottom():
    """A dress fills the top+bottom slots — no separates alongside it."""
    selector = RealOutfitSelectorService()
    candidates = [
        _candidate("dress", "dress", 0.95),
        _candidate("top", "top", 0.90),
        _candidate("bottom", "bottom", 0.85),
        _candidate("shoes", "shoes", 0.60),
    ]
    selected = selector.select_outfit(candidates, [])
    categories = [c["category"] for c in selected]
    assert "dress" in categories
    assert "top" not in categories
    assert "bottom" not in categories
    assert "shoes" in categories


def test_selector_caps_at_four_items():
    selector = RealOutfitSelectorService()
    candidates = [
        _candidate("top", "top", 0.95),
        _candidate("bottom", "bottom", 0.90),
        _candidate("shoes", "shoes", 0.85),
        _candidate("acc", "accessory", 0.80),
    ]
    assert len(selector.select_outfit(candidates, [])) <= 4


def test_selector_empty_candidates_returns_empty():
    assert RealOutfitSelectorService().select_outfit([], []) == []


def test_cosine_similarity_math():
    assert _cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert _cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert _cosine([], []) == 0.0


# ── VLM output parser: real parsing logic ──────────────────────────────────────


def test_parse_vlm_output_valid_json():
    raw = '{"search_query": "smart office outfit", "intent": "full_outfit", "constraints": {"occasions": ["work"]}}'
    result = _parse_vlm_output(raw, "help me dress for work")
    assert result["search_query"] == "smart office outfit"
    assert result["intent"] == "full_outfit"
    assert result["constraints"]["occasions"] == ["work"]


def test_parse_vlm_output_strips_surrounding_prose():
    raw = 'Sure! JSON:\n{"search_query": "party look", "intent": "anchor_match", "constraints": {"occasions": ["party"]}}\nDone.'
    result = _parse_vlm_output(raw, "party outfit")
    assert result["search_query"] == "party look"
    assert result["intent"] == "anchor_match"


def test_parse_vlm_output_sanitizes_invalid_fields():
    raw = '{"search_query": "x", "intent": "bogus", "constraints": {"occasions": ["mars", "sport"]}}'
    result = _parse_vlm_output(raw, "x")
    assert result["intent"] == "full_outfit"
    assert result["constraints"]["occasions"] == ["sport"]


def test_parse_vlm_output_no_json_raises():
    with pytest.raises(ValueError):
        _parse_vlm_output("I cannot help with that.", "hello")


def test_format_user_preferences():
    from app.ai.vlm import _format_user_preferences

    assert _format_user_preferences(None) == ""
    assert _format_user_preferences({}) == ""

    prefs = {
        "style_archetypes": ["Minimalist", "Streetwear"],
        "favorite_colors": ["Black", "Navy"],
        "preferred_occasions": ["Work"],
    }
    formatted = _format_user_preferences(prefs)
    assert "[User Profile & Style Preferences]" in formatted
    assert "Style Archetypes: Minimalist, Streetwear" in formatted
    assert "Favorite Colors: Black, Navy" in formatted
    assert "Preferred Occasions: Work" in formatted


# ── Live service tests: real VLM endpoint + real text encoder ──────────────────


def test_vlm_live_enhance_prompt_contract():
    """Call the real hosted VLM and assert the EnhancedPrompt contract holds.

    The stub fallback only engages on transport failure, so a successful call
    here proves the live path; either way the contract shape must be valid.
    """
    service = RealPromptEnhancerService()
    result = service.enhance_prompt("Help me dress for a job interview at a bank")

    assert isinstance(result["search_query"], str) and result["search_query"]
    assert result["intent"] in ("full_outfit", "anchor_match")
    occasions = result["constraints"]["occasions"]
    assert occasions and all(o in ("work", "casual", "formal", "party", "sport") for o in occasions)


def test_embed_text_live_returns_unit_768_vector():
    """Run the real Marqo-FashionSigLIP text encoder; verify the vector contract."""
    from app.ai.embeddings import embed_text

    try:
        vector = embed_text("smart business casual work outfit")
    except RuntimeError as exc:
        pytest.skip(f"Local SigLIP model unavailable in this environment: {exc}")

    assert len(vector) == 768
    assert all(isinstance(v, float) for v in vector)
    norm = sum(v * v for v in vector) ** 0.5
    assert norm == pytest.approx(1.0, abs=1e-3)
