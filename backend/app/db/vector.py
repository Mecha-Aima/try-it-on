"""ChromaDB vector store client.

Collection: ``wardrobe_embeddings``
Key:        user_id + item_id (compound document ID: "{user_id}::{item_id}")
Embedding:  768-dim Marqo-FashionSigLIP vector
Metadata:   category, occasion_tags (comma-separated), color, item_id, user_id

Usage:
    from app.db.vector import upsert_item, query_similar, delete_item
"""

from __future__ import annotations

import json

import chromadb
from chromadb.api.models.Collection import Collection

from app.config import settings

_COLLECTION_NAME = "wardrobe_embeddings"
_EMBEDDING_DIM = 768  # Marqo-FashionSigLIP ViT-B-16


def _get_client() -> chromadb.PersistentClient:
    """Return a persistent ChromaDB client at the configured path."""
    return chromadb.PersistentClient(path=settings.chroma_path)


def _get_collection() -> Collection:
    """Return (or create) the wardrobe embeddings collection."""
    client = _get_client()
    return client.get_or_create_collection(
        name=_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},  # cosine similarity for Marqo-FashionSigLIP
    )


def _doc_id(user_id: str, item_id: str) -> str:
    """Compound document ID that scopes items per user."""
    return f"{user_id}::{item_id}"


def upsert_item(
    *,
    user_id: str,
    item_id: str,
    embedding: list[float],
    category: str,
    occasion_tags: list[str],
    color: str,
) -> None:
    """Insert or update a wardrobe item's embedding and metadata.

    Args:
        user_id:       UUID string of the item owner.
        item_id:       UUID string of the wardrobe item.
        embedding:     768-dim Marqo-FashionSigLIP vector.
        category:      Garment category (top|bottom|dress|shoes|accessory).
        occasion_tags: List of occasion strings.
        color:         Dominant colour description.
    """
    collection = _get_collection()
    collection.upsert(
        ids=[_doc_id(user_id, item_id)],
        embeddings=[embedding],
        metadatas=[
            {
                "user_id": user_id,
                "item_id": item_id,
                "category": category,
                "occasion_tags": json.dumps(occasion_tags),
                "color": color,
            }
        ],
    )


def query_similar(
    *,
    user_id: str,
    query_embedding: list[float],
    top_k: int = 20,
    category_filter: str | None = None,
) -> list[dict]:
    """Find the top-k most similar wardrobe items for a user.

    Args:
        user_id:          UUID string — results are scoped to this user only.
        query_embedding:  768-dim Marqo-FashionSigLIP text embedding of the search query.
        top_k:            Maximum number of results to return.
        category_filter:  If provided, restrict results to this garment category.

    Returns:
        List of metadata dicts (user_id, item_id, category, occasion_tags, color)
        ordered by descending cosine similarity.
    """
    collection = _get_collection()

    where: dict = {"user_id": {"$eq": user_id}}
    if category_filter is not None:
        where = {
            "$and": [
                {"user_id": {"$eq": user_id}},
                {"category": {"$eq": category_filter}},
            ]
        }

    count = collection.count()
    if count == 0:
        return []

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, count),
        where=where,
        include=["metadatas", "distances"],
    )

    metadatas: list[dict] = results.get("metadatas", [[]])[0]
    distances: list[float] = results.get("distances", [[]])[0]

    output = []
    for meta, dist in zip(metadatas, distances):
        output.append(
            {
                **meta,
                "occasion_tags": json.loads(meta.get("occasion_tags", "[]")),
                "similarity": 1.0 - dist,  # cosine distance → similarity
            }
        )
    return output


def get_embeddings_by_ids(*, user_id: str, item_ids: list[str]) -> dict[str, list[float]]:
    """Fetch stored embeddings for specific wardrobe items owned by a user.

    Used by the item-anchored matching flow, where the anchor item's stored
    image embedding becomes the retrieval query vector.

    Args:
        user_id:  UUID string of the item owner.
        item_ids: Wardrobe item UUID strings to look up.

    Returns:
        Mapping of item_id -> embedding for items found in the collection.
        Missing items are simply absent from the dict.
    """
    if not item_ids:
        return {}

    collection = _get_collection()
    results = collection.get(
        ids=[_doc_id(user_id, item_id) for item_id in item_ids],
        include=["embeddings", "metadatas"],
    )

    embeddings: dict[str, list[float]] = {}
    for meta, emb in zip(results.get("metadatas", []), results.get("embeddings", [])):
        embeddings[meta["item_id"]] = list(emb)
    return embeddings


def delete_item(*, user_id: str, item_id: str) -> None:
    """Remove a wardrobe item's embedding from the vector store.

    Args:
        user_id:  UUID string of the item owner.
        item_id:  UUID string of the wardrobe item.
    """
    collection = _get_collection()
    collection.delete(ids=[_doc_id(user_id, item_id)])
