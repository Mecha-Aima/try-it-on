"""Chat routes: occasion-based recommendation and item-anchored matching."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import psycopg2.extras
from fastapi import APIRouter, HTTPException, status

from app.ai.interfaces import OutfitCandidate
from app.ai.resilience import call_with_retry
from app.ai.stubs import (
    outfit_selector_service,
    prompt_enhancer_service,
)
from app.db.neon import get_connection
from app.db.vector import query_similar
from app.dependencies import CurrentUser
from app.models.schemas import (
    AnchorMatchRequest,
    AnchorMatchResponse,
    ChatMessageRequest,
    ChatMessageResponse,
    GarmentCategory,
    OccasionTag,
    OutfitItem,
    OutfitRecommendation,
    ProcessingStatus,
    WardrobeItemOut,
)
from app.routes.wardrobe import _row_to_item

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/message", response_model=ChatMessageResponse)
def send_message(body: ChatMessageRequest, user: CurrentUser) -> ChatMessageResponse:
    """Occasion-based recommendation flow with retry resilience and category-aware selection.

    Flow: prompt → enhance_prompt (stub/vlm) → vector query →
          query_similar → select_outfit (stub/selector) → outfit response.
    """
    # Step 1: Enhance prompt using resilience retry helper
    enhanced = call_with_retry(prompt_enhancer_service.enhance_prompt, body.message)

    # Step 2: Use a fixed stub embedding to query the vector store.
    # Phase 1 replaces this with a real Marqo-FashionSigLIP text embedding call.
    stub_query_embedding = [0.1] * 768

    vector_results = query_similar(
        user_id=user.id,
        query_embedding=stub_query_embedding,
        top_k=20,
    )

    # Step 3: Build OutfitCandidate dicts from vector results
    candidates: list[OutfitCandidate] = [
        OutfitCandidate(
            item_id=r["item_id"],
            image_path="",
            category=r["category"],
            embedding=[0.1] * 768,  # stub — real embedding not stored in ChromaDB metadata
            occasion_tags=r.get("occasion_tags", []),
        )
        for r in vector_results
    ]

    # Step 4: Category-aware outfit selection with retry resilience
    selected = call_with_retry(outfit_selector_service.select_outfit, candidates, stub_query_embedding)

    # Step 5: If no wardrobe items are available yet, return a stub outfit
    outfit_items: list[OutfitItem] = []
    if selected:
        # Fetch image_paths from DB for selected item IDs
        selected_ids = [s["item_id"] for s in selected]
        with get_connection() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    "SELECT id, image_path, category FROM wardrobe_items WHERE id::text = ANY(%s) AND user_id = %s",
                    (selected_ids, user.id),
                )
                db_rows = {str(r["id"]): r for r in cur.fetchall()}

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

    # Stub outfit if wardrobe is empty (allows Frontend to build UI without data)
    if not outfit_items:
        outfit_items = [
            OutfitItem(
                item_id=uuid.uuid4(),
                image_path="/uploads/stub/top.png",
                category=GarmentCategory.top,
            ),
            OutfitItem(
                item_id=uuid.uuid4(),
                image_path="/uploads/stub/bottom.png",
                category=GarmentCategory.bottom,
            ),
        ]

    message_id = uuid.uuid4()
    occasion = enhanced["constraints"].get("occasions", ["casual"])[0]

    outfit = OutfitRecommendation(
        title=_outfit_title(occasion, enhanced["intent"]),
        items=outfit_items,
    )

    # Persist both sides of the exchange to chat_messages
    now = datetime.now(timezone.utc)
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO chat_messages (id, user_id, role, content, created_at) VALUES (%s, %s, %s, %s, %s)",
                (str(uuid.uuid4()), user.id, "user", body.message, now),
            )
            cur.execute(
                "INSERT INTO chat_messages (id, user_id, role, content, outfit_json, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
                (str(message_id), user.id, "assistant", outfit.title, outfit.model_dump_json(), now),
            )

    return ChatMessageResponse(
        message_id=message_id,
        role="assistant",
        outfit=outfit,
    )


@router.post("/anchor", response_model=AnchorMatchResponse)
def anchor_match(body: AnchorMatchRequest, user: CurrentUser) -> AnchorMatchResponse:
    """Item-anchored matching: find complementary wardrobe items for an anchor piece."""
    # Fetch the anchor item
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, user_id, image_path, status, category,
                       occasion_tags, color, embedding_id, created_at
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

    # Determine complementary categories to retrieve
    complementary = _complementary_categories(anchor_item.category)

    # Stub query embedding — Phase 1 replaces with real Marqo-FashionSigLIP embedding of anchor image
    stub_embedding = [0.1] * 768

    matches: list[WardrobeItemOut] = []
    for cat in complementary:
        results = query_similar(
            user_id=user.id,
            query_embedding=stub_embedding,
            top_k=3,
            category_filter=cat.value,
        )
        if results:
            item_ids = [r["item_id"] for r in results]
            with get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(
                        "SELECT id, user_id, image_path, status, category, occasion_tags, color, embedding_id, created_at FROM wardrobe_items WHERE id::text = ANY(%s) AND user_id = %s",
                        (item_ids, user.id),
                    )
                    for row in cur.fetchall():
                        matches.append(_row_to_item(row))

    return AnchorMatchResponse(anchor_item=anchor_item, matches=matches)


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
