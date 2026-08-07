"""Abstract AI service interfaces defined as Python Protocols.

These are the ONLY way the orchestration layer may call AI functionality.
Real implementations (Phase 1-3) swap in by satisfying these protocols —
no orchestration code changes required.

All four signatures map directly to the dev spec:
  - segment_and_embed(image_bytes) -> list[SegmentAndEmbedResult]
  - select_outfit(candidates, query_embedding) -> list[OutfitCandidate]
  - enhance_prompt(user_text) -> EnhancedPrompt
  - generate_tryon(avatar_image, outfit_images) -> bytes
"""

from __future__ import annotations

from typing import Protocol, TypedDict, runtime_checkable


# ── Result shapes ───────────────────────────────────────────────────────────────


class GarmentTags(TypedDict):
    """Auto-inferred metadata attached to each detected garment."""

    category: str
    """Garment category: top | bottom | dress | shoes | accessory."""

    occasion_tags: list[str]
    """Occasion tags: work | casual | formal | party | sport."""

    color: str
    """Dominant color description (e.g. "navy blue", "white")."""


class SegmentAndEmbedResult(TypedDict):
    """Output shape for one garment detected in an uploaded image."""

    crop: bytes
    """JPEG/PNG bytes of the isolated garment crop."""

    embedding: list[float]
    """Marqo-FashionSigLIP image embedding vector (768 dimensions)."""

    tags: GarmentTags
    """Auto-inferred garment metadata."""


class OutfitCandidate(TypedDict):
    """A wardrobe item considered during outfit selection."""

    item_id: str
    """UUID of the wardrobe item (string form)."""

    image_path: str
    """Server-relative path to the item image."""

    category: str
    """Garment category: top | bottom | dress | shoes | accessory."""

    embedding: list[float]
    """Marqo-FashionSigLIP image embedding vector (768 dimensions)."""

    occasion_tags: list[str]
    """Occasion tags stored at upload time."""


class EnhancedPrompt(TypedDict):
    """VLM-enriched representation of a user's styling request and chatbot agent response."""

    action: str
    """Agent decision: chat (casual/Q&A) | recommend_outfit | anchor_match."""

    reply_text: str
    """Natural-language agent response or conversational commentary."""

    search_query: str
    """Rewritten search query optimised for FashionCLIP text embedding."""

    intent: str
    """Classification of the user's request: full_outfit | anchor_match."""

    constraints: dict[str, list[str]]
    """Extracted constraints, e.g. {"occasions": ["work"], "exclude_categories": []}."""


# ── Service protocols ───────────────────────────────────────────────────────────


@runtime_checkable
class SegmentationService(Protocol):
    """Segments a clothing photo and embeds each detected garment."""

    def segment_and_embed(self, image_bytes: bytes) -> list[SegmentAndEmbedResult]:
        """Detect garments in *image_bytes* and return one result per garment.

        Args:
            image_bytes: Raw bytes of a JPEG or PNG image (may contain multiple
                garments or a full outfit flat-lay).

        Returns:
            A list with one entry per detected garment. Returns an empty list if
            no garments are detected. Never raises on low-quality images — callers
            should handle an empty result gracefully.
        """
        ...


@runtime_checkable
class OutfitSelectorService(Protocol):
    """Selects a coherent, category-complete outfit from embedding candidates."""

    def select_outfit(
        self,
        candidates: list[OutfitCandidate],
        query_embedding: list[float],
    ) -> list[OutfitCandidate]:
        """Choose a complete outfit from *candidates* best matching *query_embedding*.

        Selection rules (enforced by the real implementation, respected by stubs):
        - At most one top OR one dress (not both).
        - At most one bottom (skip if dress is selected).
        - At most one pair of shoes.
        - At most one accessory.
        - Total outfit size: 1–4 items.

        Args:
            candidates: Wardrobe items retrieved by vector similarity search.
            query_embedding: FashionCLIP text embedding of the enhanced query.

        Returns:
            A subset of *candidates* forming a single coherent outfit.
            Returns an empty list if no valid outfit can be assembled.
        """
        ...


@runtime_checkable
class PromptEnhancerService(Protocol):
    """Rewrites a user's natural-language prompt into a structured search query and agent decision."""

    def enhance_prompt(
        self,
        user_text: str,
        history: list[dict[str, str]] | None = None,
        attached_image_description: str | None = None,
        user_preferences: dict[str, list[str]] | None = None,
    ) -> EnhancedPrompt:
        """Parse *user_text*, session *history*, and *user_preferences* to decide agent action and search parameters.

        Args:
            user_text: Raw user message.
            history: Optional list of previous chat messages [{"role": "user"|"assistant", "content": "..."}].
            attached_image_description: Optional description of an attached image.
            user_preferences: Optional style preferences e.g. {"style_archetypes": [...], "favorite_colors": [...], "preferred_occasions": [...]}.

        Returns:
            An EnhancedPrompt with action ('chat'|'recommend_outfit'|'anchor_match'),
            reply_text, search_query, intent classification, and constraints.
        """
        ...


@runtime_checkable
class TryOnService(Protocol):
    """Generates a virtual try-on image of the user wearing an outfit."""

    def generate_tryon(
        self,
        avatar_image: bytes,
        outfit_images: list[bytes | tuple[bytes, str]],
    ) -> bytes:
        """Composite *outfit_images* onto *avatar_image* via CatVTON.

        Args:
            avatar_image: JPEG/PNG bytes of the user's full-body photo.
            outfit_images: List of garment items, where each item is image bytes
                or a tuple of (image_bytes, category_string).

        Returns:
            JPEG/PNG bytes of the generated try-on image.

        Raises:
            RuntimeError: If the try-on service is unavailable or rate-limited.
                Callers must handle this and surface a clear error to the user.
        """
        ...
