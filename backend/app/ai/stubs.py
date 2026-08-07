"""Stub implementations of all four AI service protocols.

These return fixed, realistic sample data — zero external calls, zero model loading.
They satisfy every Protocol defined in interfaces.py and are used by the orchestration
layer in Phase 0 so Backend and Frontend can develop without waiting on real models.

Swap pattern (Phase 1-3):
    # Before (Phase 0)
    segmentation_service: SegmentationService = StubSegmentationService()

    # After (Phase 1) — orchestration code unchanged
    segmentation_service: SegmentationService = RealSegmentationService()
"""

from __future__ import annotations

import struct
import zlib

from app.ai.interfaces import (
    EnhancedPrompt,
    GarmentTags,
    OutfitCandidate,
    PromptEnhancerService,
    SegmentAndEmbedResult,
    SegmentationService,
    OutfitSelectorService,
    TryOnService,
)


# ── Shared minimal image fixtures ───────────────────────────────────────────────

def _make_stub_png(width: int = 1, height: int = 1) -> bytes:
    """Return a valid minimal PNG file (white pixel) as raw bytes.

    No external libraries — pure Python struct/zlib so tests run anywhere.
    """
    def _chunk(tag: bytes, data: bytes) -> bytes:
        length = struct.pack(">I", len(data))
        crc = struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return length + tag + data + crc

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_row = b"\x00" + b"\xff\xff\xff" * width
    idat_data = zlib.compress(raw_row * height)

    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", idat_data)
        + _chunk(b"IEND", b"")
    )


_STUB_PNG: bytes = _make_stub_png()
_STUB_EMBEDDING_DIM: int = 768  # Marqo-FashionSigLIP ViT-B-16 output dimension


def _stub_embedding(seed: float = 0.1) -> list[float]:
    """Return a unit-normalised stub embedding vector."""
    raw = [seed + i * 0.001 for i in range(_STUB_EMBEDDING_DIM)]
    norm = sum(v * v for v in raw) ** 0.5
    return [v / norm for v in raw]


# ── Stub: Segmentation + Embedding ─────────────────────────────────────────────


class StubSegmentationService:
    """Returns 2 plausible garment crops with realistic tags and stub embeddings.

    Simulates a photo containing a top and a bottom, which is the most common
    wardrobe upload scenario.
    """

    def segment_and_embed(self, image_bytes: bytes) -> list[SegmentAndEmbedResult]:
        """Return 2 stub garment results regardless of input image content."""
        top_tags: GarmentTags = {
            "category": "top",
            "occasion_tags": ["casual", "work"],
            "color": "white",
        }
        bottom_tags: GarmentTags = {
            "category": "bottom",
            "occasion_tags": ["casual", "formal"],
            "color": "navy blue",
        }
        return [
            SegmentAndEmbedResult(
                crop=_STUB_PNG,
                embedding=_stub_embedding(seed=0.10),
                tags=top_tags,
            ),
            SegmentAndEmbedResult(
                crop=_STUB_PNG,
                embedding=_stub_embedding(seed=0.20),
                tags=bottom_tags,
            ),
        ]


# ── Stub: Outfit Selector ───────────────────────────────────────────────────────


class StubOutfitSelectorService:
    """Returns the first category-valid subset of candidates as the outfit.

    Enforces the category rules defined in the Protocol docstring:
    one top OR dress, one bottom (skip if dress), one shoes, one accessory.
    """

    _CATEGORY_SLOTS: list[str] = ["top", "dress", "bottom", "shoes", "accessory"]
    _DRESS_EXCLUDES: frozenset[str] = frozenset({"top", "bottom"})

    def select_outfit(
        self,
        candidates: list[OutfitCandidate],
        query_embedding: list[float],
    ) -> list[OutfitCandidate]:
        """Select a coherent outfit obeying category slot rules."""
        selected: list[OutfitCandidate] = []
        filled_slots: set[str] = set()
        has_dress = False

        for candidate in candidates:
            category = candidate["category"]

            # Skip conflicting categories when dress is already selected
            if has_dress and category in self._DRESS_EXCLUDES:
                continue

            # Each slot filled at most once
            if category in filled_slots:
                continue

            selected.append(candidate)
            filled_slots.add(category)

            if category == "dress":
                has_dress = True
                filled_slots.update(self._DRESS_EXCLUDES)

            if len(selected) == 4:
                break

        return selected


# ── Stub: Prompt Enhancer ───────────────────────────────────────────────────────


class StubPromptEnhancerService:
    """Parses simple occasion keywords from user text into a structured prompt.

    No model calls — uses keyword matching against a fixed vocabulary.
    The real VLM implementation (Phase 2) will replace this with SmolVLM/Qwen2-VL.
    """

    _OCCASION_KEYWORDS: dict[str, str] = {
        "work": "work",
        "office": "work",
        "formal": "formal",
        "interview": "formal",
        "party": "party",
        "club": "party",
        "casual": "casual",
        "weekend": "casual",
        "sport": "sport",
        "gym": "sport",
        "workout": "sport",
    }

    _OCCASION_QUERIES: dict[str, str] = {
        "work": "smart business casual work outfit professional attire",
        "formal": "formal elegant sophisticated outfit black tie",
        "party": "stylish party outfit evening look trendy",
        "casual": "comfortable casual everyday outfit relaxed style",
        "sport": "athletic sportswear activewear functional outfit",
    }

    def enhance_prompt(
        self,
        user_text: str,
        history: list[dict[str, str]] | None = None,
        attached_image_description: str | None = None,
        user_preferences: dict[str, list[str]] | None = None,
    ) -> EnhancedPrompt:
        """Classify intent and extract occasion constraints from *user_text* and optional context."""
        lower = user_text.lower()

        # Detect occasion from keywords
        detected_occasion: str | None = None
        for keyword, occasion in self._OCCASION_KEYWORDS.items():
            if keyword in lower:
                detected_occasion = occasion
                break

        # Detect anchor-match intent
        is_anchor = any(
            phrase in lower
            for phrase in ("match this", "goes with", "pair with", "complement")
        ) or bool(attached_image_description)

        # Detect casual chat / fashion Q&A intent
        is_casual_chat = any(
            lower.startswith(p) for p in ("hi", "hello", "hey", "what is", "why", "tell me about", "tips for")
        ) and not detected_occasion and not is_anchor

        action = "chat" if is_casual_chat else ("anchor_match" if is_anchor else "recommend_outfit")
        intent = "anchor_match" if is_anchor else "full_outfit"
        occasion_list = [detected_occasion] if detected_occasion else ["casual"]
        search_query = self._OCCASION_QUERIES.get(
            occasion_list[0],
            f"stylish outfit for {user_text}",
        )

        reply_text = (
            "Fashion is all about self-expression! Let me know if you'd like an outfit recommendation from your wardrobe."
            if action == "chat"
            else f"I've selected some pieces from your wardrobe for {occasion_list[0]} style."
        )

        return EnhancedPrompt(
            action=action,
            reply_text=reply_text,
            search_query=search_query,
            intent=intent,
            constraints={"occasions": occasion_list},
        )


# ── Stub: Try-On ────────────────────────────────────────────────────────────────


class StubTryOnService:
    """Returns a valid stub PNG — no model call, no external dependency."""

    def generate_tryon(
        self,
        avatar_image: bytes,
        outfit_images: list[bytes | tuple[bytes, str]],
    ) -> bytes:
        """Return a minimal valid PNG as the stub try-on result.

        The real CatVTON implementation (Phase 3) replaces this with an
        actual Hugging Face Space API call.
        """
        return _STUB_PNG


# ── Module-level singleton instances (import these in orchestration code) ────────
# Phase 2 DI swaps: real selector + VLM prompt enhancer replace the stubs.
# Imported lazily here to avoid a circular import (vlm.py uses the stub as fallback).


class _LazySegmentationService:
    _service: SegmentationService | None = None

    def _get_service(self) -> SegmentationService:
        if self._service is None:
            from app.ai.segmentation import RealSegmentationService

            self._service = RealSegmentationService()
        return self._service

    def segment_and_embed(self, image_bytes: bytes) -> list[SegmentAndEmbedResult]:
        return self._get_service().segment_and_embed(image_bytes)


class _LazyTryOnService:
    _service: TryOnService | None = None

    def _get_service(self) -> TryOnService:
        if self._service is None:
            from app.ai.tryon import RealTryOnService

            self._service = RealTryOnService()
        return self._service

    def generate_tryon(self, avatar_image: bytes, outfit_images: list[bytes | tuple[bytes, str]]) -> bytes:
        return self._get_service().generate_tryon(avatar_image, outfit_images)


def _build_outfit_selector() -> OutfitSelectorService:
    from app.ai.selector import RealOutfitSelectorService

    return RealOutfitSelectorService()


def _build_prompt_enhancer() -> PromptEnhancerService:
    from app.ai.vlm import RealPromptEnhancerService

    return RealPromptEnhancerService()


class _LazyOutfitSelectorService:
    _service: OutfitSelectorService | None = None

    def _get_service(self) -> OutfitSelectorService:
        if self._service is None:
            self._service = _build_outfit_selector()
        return self._service

    def select_outfit(self, candidates: list[OutfitCandidate], query_embedding: list[float]) -> list[OutfitCandidate]:
        return self._get_service().select_outfit(candidates, query_embedding)


class _LazyPromptEnhancerService:
    _service: PromptEnhancerService | None = None

    def _get_service(self) -> PromptEnhancerService:
        if self._service is None:
            self._service = _build_prompt_enhancer()
        return self._service

    def enhance_prompt(
        self,
        user_text: str,
        history: list[dict[str, str]] | None = None,
        attached_image_description: str | None = None,
        user_preferences: dict[str, list[str]] | None = None,
    ) -> EnhancedPrompt:
        return self._get_service().enhance_prompt(
            user_text,
            history=history,
            attached_image_description=attached_image_description,
            user_preferences=user_preferences,
        )


segmentation_service: SegmentationService = _LazySegmentationService()
tryon_service: TryOnService = _LazyTryOnService()
outfit_selector_service: OutfitSelectorService = _LazyOutfitSelectorService()
prompt_enhancer_service: PromptEnhancerService = _LazyPromptEnhancerService()
