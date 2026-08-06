"""Text embedding for chat queries via the local Marqo-FashionSigLIP model.

Uses the same model and tokenizer that embed wardrobe images at upload time
(see app/ai/segmentation.py), so text queries and item images live in one
embedding space and ChromaDB cosine similarity is meaningful across both.
"""

from __future__ import annotations

import logging

from app.ai import segmentation

logger = logging.getLogger(__name__)


def embed_text(text: str) -> list[float]:
    """Embed a text query into the 768-dim Marqo-FashionSigLIP vector space.

    Args:
        text: Natural-language fashion query (e.g. an enhanced search prompt).

    Returns:
        Unit-normalized 768-dim embedding suitable for ChromaDB cosine search.

    Raises:
        RuntimeError: If the local model is unavailable — callers should treat
            this as an AI-service failure and surface/alias it accordingly.
    """
    model, _ = segmentation._get_local_fashion_siglip()
    tokenizer = segmentation._siglip_tokenizer
    if model is None or tokenizer is None:
        raise RuntimeError("Marqo-FashionSigLIP text encoder is not available")

    import torch

    tokens = tokenizer([text])
    with torch.no_grad():
        features = model.encode_text(tokens, normalize=True)
    return features[0].tolist()
