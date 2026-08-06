"""Chat routes: occasion-based recommendation and item-anchored matching.

Orchestration only — every AI capability is reached through the Protocol
singletons in app.ai.stubs (the DI swap point), never called directly.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

import psycopg2.extras
from fastapi import APIRouter, HTTPException, status

from app.ai.embeddings import embed_text
from app.ai.interfaces import OutfitCandidate
from app.ai.resilience import call_with_retry
from app.ai.stubs import (
    outfit_selector_service,
    prompt_enhancer_service,
)
from app.db.neon import get_connection
from app.db.vector import get_embeddings_by_ids, query_similar
from app.dependencies import CurrentUser
from app.models.schemas import (
    AnchorMatchRequest,
    AnchorMatchResponse,
    ChatMessageRequest,
    ChatMessageResponse,
    GarmentCategory,
    OutfitItem,
    OutfitRecommendation,
    WardrobeItemOut,
)
from app.routes.wardrobe import _row_to_item

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

_NO_MATCH_TEXT = (
    "I couldn't find enough matching items in your wardrobe for that request. "
    "Try uploading a few more pieces, or rephrase with a different occasion."
)


@router.post("/message", response_model=ChatMessageResponse)
def send_message(body: ChatMessageRequest, user: CurrentUser) -> ChatMessageResponse:
    """Occasion-based recommendation flow.

    Pipeline: user prompt → VLM enhance_prompt (retry-wrapped) → Marqo-FashionSigLIP
    text embedding → ChromaDB similarity search → category-aware selector →
    outfit response. Returns a no-match text response (outfit=None) when the
    wardrobe has no usable items.
    """
    # Step 1: VLM prompt enhancement (retries, then stub fallback inside the service)
    enhanced = call_with_retry(prompt_enhancer_service.enhance_prompt, body.message)

    # Step 2: Embed the enhanced query in the same space as wardrobe images
    try:
        query_embedding = call_with_retry(embed_text, enhanced["search_query"])
    except Exception as exc:
        logger.error("Text embedding failed for chat message: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": {"code": "AI_SERVICE_UNAVAILABLE",
                              "message": "The styling service is temporarily unavailable. Please try again."}},
        )

    # Step 3: Vector similarity search over the user's wardrobe
    vector_results = query_similar(
        user_id=user.id,
        query_embedding=query_embedding,
        top_k=20,
    )

    # Step 4: Category-aware outfit selection (retry-wrapped)
    candidates: list[OutfitCandidate] = [
        OutfitCandidate(
            item_id=r["item_id"],
            image_path="",
            category=r["category"],
            embedding=[],
            occasion_tags=r.get("occasion_tags", []),
            similarity=r.get("similarity", 0.0),
        )
        for r in vector_results
    ]
    selected = call_with_retry(
        outfit_selector_service.select_outfit, candidates, query_embedding
    )

    message_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    # Step 5a: No-match path — persist the exchange, return text-only response
    if not selected:
        _persist_exchange(user.id, body.message, message_id, _NO_MATCH_TEXT, None, now)
        return ChatMessageResponse(
            message_id=message_id,
            role="assistant",
            outfit=None,
            text=_NO_MATCH_TEXT,
        )

    # Step 5b: Resolve image paths for selected items from Postgres
    selected_ids = [s["item_id"] for s in selected]
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT id, image_path, category FROM wardrobe_items "
                "WHERE id::text = ANY(%s) AND user_id = %s",
                (selected_ids, user.id),
            )
            db_rows = {str(r["id"]): r for r in cur.fetchall()}

    outfit_items: list[OutfitItem] = []
    for candidate in selected:
        db_row = db_rows.get(candidate["item_id"])
        if db_row:
            outfit_items.append(
                OutfitItem(
                    item_id=uuid.UUID(candidate["item_id"]),
                    image_path=db_row["image_path"],
                    category=GarmentCategory(candidate["category"]),
                )
            )

    if not outfit_items:
        _persist_exchange(user.id, body.message, message_id, _NO_MATCH_TEXT, None, now)
        return ChatMessageResponse(
            message_id=message_id,
            role="assistant",
            outfit=None,
            text=_NO_MATCH_TEXT,
        )

    occasion = enhanced["constraints"].get("occasions", ["casual"])[0]
    outfit = OutfitRecommendation(
        title=_outfit_title(occasion, enhanced["intent"]),
        items=outfit_items,
    )

    _persist_exchange(user.id, body.message, message_id, outfit.title, outfit, now)

    return ChatMessageResponse(
        message_id=message_id,
        role="assistant",
        outfit=outfit,
    )


@router.post("/anchor", response_model=AnchorMatchResponse)
def anchor_match(body: AnchorMatchRequest, user: CurrentUser) -> AnchorMatchResponse:
    """Item-anchored matching: find complementary wardrobe items for an anchor piece.

    The anchor item's stored image embedding is the retrieval query; search is
    constrained to complementary categories (top↔bottom/shoes/accessory, etc.).
    """
    # Fetch the anchor item
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, user_id, image_path, status, category,
                       occasion_tags, color, name, material, season,
                       embedding_id, created_at
                FROM wardrobe_items
                WHERE id = %s AND user_id = %s
                """,
                (str(body.anchor_item_id), user.id),
            )
            anchor_row = cur.fetchone()

    if anchor_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": "Anchor item not found"}},
        )

    anchor_item = _row_to_item(anchor_row)

    # The anchor's stored image embedding drives retrieval — no new model call
    anchor_embeddings = get_embeddings_by_ids(
        user_id=user.id, item_ids=[str(body.anchor_item_id)]
    )
    anchor_embedding = anchor_embeddings.get(str(body.anchor_item_id))

    matches: list[WardrobeItemOut] = []
    if anchor_embedding is not None:
        # If the user added a free-text constraint, blend it in via text embedding
        query_embedding = anchor_embedding
        if body.query:
            try:
                query_embedding = call_with_retry(embed_text, body.query)
            except Exception as exc:
                logger.warning("Anchor query embedding failed, using anchor embedding: %s", exc)

        anchor_id_str = str(body.anchor_item_id)
        for category in _complementary_categories(anchor_item.category):
            results = query_similar(
                user_id=user.id,
                query_embedding=query_embedding,
                top_k=3,
                category_filter=category.value,
            )
            item_ids = [r["item_id"] for r in results if r["item_id"] != anchor_id_str]
            if not item_ids:
                continue
            with get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(
                        "SELECT id, user_id, image_path, status, category, occasion_tags, "
                        "color, name, material, season, embedding_id, created_at "
                        "FROM wardrobe_items WHERE id::text = ANY(%s) AND user_id = %s",
                        (item_ids, user.id),
                    )
                    for row in cur.fetchall():
                        matches.append(_row_to_item(row))

    return AnchorMatchResponse(anchor_item=anchor_item, matches=matches)


def _persist_exchange(
    user_id: str,
    user_message: str,
    assistant_message_id: uuid.UUID,
    assistant_content: str,
    outfit: OutfitRecommendation | None,
    now: datetime,
) -> None:
    """Write both sides of a chat exchange to the chat_messages table."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO chat_messages (id, user_id, role, content, created_at) "
                "VALUES (%s, %s, %s, %s, %s)",
                (str(uuid.uuid4()), user_id, "user", user_message, now),
            )
            cur.execute(
                "INSERT INTO chat_messages (id, user_id, role, content, outfit_json, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    str(assistant_message_id),
                    user_id,
                    "assistant",
                    assistant_content,
                    outfit.model_dump_json() if outfit else None,
                    now,
                ),
            )


def _complementary_categories(category: GarmentCategory | None) -> list[GarmentCategory]:
    """Return the categories that complement the anchor item's category."""
    mapping: dict[GarmentCategory, list[GarmentCategory]] = {
        GarmentCategory.top: [GarmentCategory.bottom, GarmentCategory.shoes, GarmentCategory.accessory],
        GarmentCategory.bottom: [GarmentCategory.top, GarmentCategory.shoes, GarmentCategory.accessory],
        GarmentCategory.dress: [GarmentCategory.shoes, GarmentCategory.accessory],
        GarmentCategory.shoes: [GarmentCategory.top, GarmentCategory.bottom],
        GarmentCategory.accessory: [GarmentCategory.top, GarmentCategory.bottom],
    }
    if category is None:
        return [GarmentCategory.top, GarmentCategory.bottom]
    return mapping.get(category, [])


def _outfit_title(occasion: str, intent: str) -> str:
    """Generate a readable outfit title from occasion and intent."""
    titles = {
        "work": "Smart Office Look",
        "formal": "Elegant Formal Outfit",
        "party": "Party Ready Look",
        "casual": "Effortless Casual Outfit",
        "sport": "Active Sport Outfit",
    }
    return titles.get(occasion, f"Curated Outfit for {occasion.title()}")
