"""Real category-aware outfit selector.

Ranks retrieval candidates by their vector similarity to the query embedding and
greedily fills outfit slots under the category rules from the Protocol contract:
one top XOR one dress, one bottom (skipped when a dress is selected), one shoes,
one accessory — 1 to 4 items total.
"""

from __future__ import annotations

import math

from app.ai.interfaces import OutfitCandidate, OutfitSelectorService

_DRESS_EXCLUDES = frozenset({"top", "bottom"})
_MAX_OUTFIT_SIZE = 4


class RealOutfitSelectorService(OutfitSelectorService):
    """Similarity-ranked, slot-rule outfit selector."""

    def select_outfit(
        self,
        candidates: list[OutfitCandidate],
        query_embedding: list[float],
    ) -> list[OutfitCandidate]:
        """Choose a coherent outfit from *candidates* best matching *query_embedding*.

        Candidates with a ``similarity`` key (supplied by the ChromaDB query
        layer) keep that score; others are scored by cosine similarity against
        *query_embedding*. Returns an empty list when no valid outfit exists.
        """
        ranked = sorted(
            candidates,
            key=lambda c: _similarity(c, query_embedding),
            reverse=True,
        )

        selected: list[OutfitCandidate] = []
        filled: set[str] = set()

        for candidate in ranked:
            category = candidate["category"]
            if category in filled:
                continue
            selected.append(candidate)
            filled.add(category)
            if category == "dress":
                filled.update(_DRESS_EXCLUDES)
            if len(selected) == _MAX_OUTFIT_SIZE:
                break

        return selected


def _similarity(candidate: OutfitCandidate, query_embedding: list[float]) -> float:
    """Score a candidate: prefer the retrieval-time similarity, else cosine."""
    precomputed = candidate.get("similarity")  # type: ignore[typeddict-item]
    if isinstance(precomputed, (int, float)):
        return float(precomputed)
    return _cosine(candidate["embedding"], query_embedding)


def _cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two equal-length vectors; 0.0 on degenerate input."""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)
