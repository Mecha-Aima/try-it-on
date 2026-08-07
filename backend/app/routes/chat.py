"""Chat routes: threads management, VLM chatbot agent, and item-anchored matching."""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg2.extras
from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status

from app.ai.embeddings import embed_text
from app.ai.interfaces import OutfitCandidate
from app.ai.resilience import call_with_retry
from app.ai.stubs import (
    outfit_selector_service,
    prompt_enhancer_service,
    segmentation_service,
)
from app.config import settings
from app.db.neon import get_connection
from app.db.vector import get_embeddings_by_ids, query_similar
from app.dependencies import CurrentUser
from app.models.schemas import (
    AnchorMatchRequest,
    AnchorMatchResponse,
    ChatAttachmentResponse,
    ChatMessageOut,
    ChatMessageRequest,
    ChatMessageResponse,
    ChatThreadDetailResponse,
    ChatThreadListResponse,
    ChatThreadOut,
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


# ── Chat Threads Management ───────────────────────────────────────────────────


@router.get("/threads", response_model=ChatThreadListResponse)
def list_threads(user: CurrentUser) -> ChatThreadListResponse:
    """List past chat threads for the current user."""
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT t.id, t.user_id, t.title, t.created_at, t.updated_at,
                       (SELECT content FROM chat_messages m
                        WHERE m.thread_id = t.id
                        ORDER BY m.created_at DESC LIMIT 1) AS snippet
                FROM chat_threads t
                WHERE t.user_id = %s
                ORDER BY t.updated_at DESC
                """,
                (user.id,),
            )
            rows = cur.fetchall()

    threads = [
        ChatThreadOut(
            id=row["id"],
            user_id=row["user_id"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            snippet=row["snippet"],
        )
        for row in rows
    ]
    return ChatThreadListResponse(threads=threads)


@router.post("/threads", response_model=ChatThreadOut, status_code=status.HTTP_201_CREATED)
def create_thread(user: CurrentUser) -> ChatThreadOut:
    """Create a new chat thread session."""
    now = datetime.now(timezone.utc)
    thread_id = uuid.uuid4()
    title = "New Styling Chat"

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO chat_threads (id, user_id, title, created_at, updated_at) "
                "VALUES (%s, %s, %s, %s, %s)",
                (str(thread_id), user.id, title, now, now),
            )
        conn.commit()

    return ChatThreadOut(
        id=thread_id,
        user_id=user.id,
        title=title,
        created_at=now,
        updated_at=now,
        snippet=None,
    )


@router.get("/threads/{thread_id}", response_model=ChatThreadDetailResponse)
def get_thread(thread_id: uuid.UUID, user: CurrentUser) -> ChatThreadDetailResponse:
    """Get thread details and message history."""
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT id, user_id, title, created_at, updated_at FROM chat_threads "
                "WHERE id = %s AND user_id = %s",
                (str(thread_id), user.id),
            )
            thread_row = cur.fetchone()
            if not thread_row:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error": {"code": "NOT_FOUND", "message": "Chat thread not found"}},
                )

            cur.execute(
                "SELECT id, thread_id, role, content, attachment_image_path, outfit_json, created_at "
                "FROM chat_messages "
                "WHERE thread_id = %s AND user_id = %s "
                "ORDER BY created_at ASC",
                (str(thread_id), user.id),
            )
            msg_rows = cur.fetchall()

    thread = ChatThreadOut(
        id=thread_row["id"],
        user_id=thread_row["user_id"],
        title=thread_row["title"],
        created_at=thread_row["created_at"],
        updated_at=thread_row["updated_at"],
        snippet=msg_rows[-1]["content"] if msg_rows else None,
    )

    messages: list[ChatMessageOut] = []
    for m in msg_rows:
        raw_outfit = m.get("outfit_json")
        outfit = None
        if raw_outfit:
            if isinstance(raw_outfit, str):
                outfit = OutfitRecommendation.model_validate_json(raw_outfit)
            else:
                outfit = OutfitRecommendation.model_validate(raw_outfit)
        messages.append(
            ChatMessageOut(
                id=m["id"],
                thread_id=m["thread_id"],
                role=m["role"],
                content=m["content"],
                attachment_image_path=m.get("attachment_image_path"),
                outfit=outfit,
                created_at=m["created_at"],
            )
        )

    return ChatThreadDetailResponse(thread=thread, messages=messages)


@router.delete("/threads/{thread_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_thread(thread_id: uuid.UUID, user: CurrentUser) -> Response:
    """Delete a chat thread and all its messages."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM chat_threads WHERE id = %s AND user_id = %s",
                (str(thread_id), user.id),
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error": {"code": "NOT_FOUND", "message": "Chat thread not found"}},
                )
        conn.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ── Chat Image Attachments ───────────────────────────────────────────────────


@router.post("/upload-attachment", response_model=ChatAttachmentResponse, status_code=status.HTTP_201_CREATED)
def upload_chat_attachment(user: CurrentUser, file: UploadFile = File(...)) -> ChatAttachmentResponse:
    """Upload an external clothing image to attach to a chat prompt."""
    content_type = file.content_type or ""
    filename_str = (file.filename or "").lower()
    if not (content_type.startswith("image/") or filename_str.endswith((".jpg", ".jpeg", ".png", ".webp"))):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INVALID_IMAGE_TYPE", "message": "Uploaded file must be a JPEG, PNG, or WEBP image."}},
        )

    ext = Path(file.filename or "image.jpg").suffix or ".jpg"
    filename = f"{uuid.uuid4()}{ext}"
    user_attachment_dir = Path(settings.upload_dir) / "chat_attachments" / user.id
    user_attachment_dir.mkdir(parents=True, exist_ok=True)

    dest_path = user_attachment_dir / filename
    contents = file.file.read()
    dest_path.write_bytes(contents)

    relative_path = f"/uploads/chat_attachments/{user.id}/{filename}"
    return ChatAttachmentResponse(attachment_image_path=relative_path)


# ── Main Chat Message Flow ────────────────────────────────────────────────────


@router.post("/message", response_model=ChatMessageResponse)
def send_message(body: ChatMessageRequest, user: CurrentUser) -> ChatMessageResponse:
    """Full-featured styling chat endpoint with multi-turn VLM agent routing."""
    now = datetime.now(timezone.utc)

    # Resolve or create thread session
    thread_id = body.thread_id
    if thread_id is not None:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id FROM chat_threads WHERE id = %s AND user_id = %s",
                    (str(thread_id), user.id),
                )
                if not cur.fetchone():
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail={"error": {"code": "NOT_FOUND", "message": "Chat thread not found"}},
                    )
    else:
        thread_id = uuid.uuid4()
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO chat_threads (id, user_id, title, created_at, updated_at) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (str(thread_id), user.id, "New Styling Chat", now, now),
                )
            conn.commit()

    # Load thread message history for VLM multi-turn context
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT role, content FROM chat_messages "
                "WHERE thread_id = %s AND user_id = %s "
                "ORDER BY created_at ASC LIMIT 14",
                (str(thread_id), user.id),
            )
            history_rows = cur.fetchall()

    history = [{"role": row["role"], "content": row["content"]} for row in history_rows]

    # Process attached external image if provided
    attached_embedding: list[float] | None = None
    attached_desc: str | None = None
    if body.attachment_image_path:
        local_file = Path(settings.upload_dir).parent / body.attachment_image_path.lstrip("/")
        if not local_file.exists():
            local_file = Path(settings.upload_dir) / body.attachment_image_path.replace("/uploads/", "")

        if local_file.exists():
            try:
                img_bytes = local_file.read_bytes()
                seg_results = call_with_retry(segmentation_service.segment_and_embed, img_bytes)
                if seg_results:
                    attached_embedding = seg_results[0]["embedding"]
                    tags = seg_results[0].get("tags", {})
                    attached_desc = (
                        f"Garment category: {tags.get('category')}, "
                        f"color: {tags.get('color')}, occasions: {', '.join(tags.get('occasion_tags', []))}"
                    )
            except Exception as exc:
                logger.warning("Segmentation/embedding of attached image failed: %s", exc)

    # Step 1: VLM Agent prompt enhancement & routing with user preferences
    user_prefs = _get_user_preferences(user.id)
    enhanced = call_with_retry(
        prompt_enhancer_service.enhance_prompt,
        body.message,
        history=history,
        attached_image_description=attached_desc,
        user_preferences=user_prefs,
    )

    action = enhanced.get("action", "recommend_outfit")
    reply_text = enhanced.get("reply_text") or ""
    message_id = uuid.uuid4()

    # ── Action A: Casual Chat / Q&A ──────────────────────────────────────────
    if action == "chat" and not body.anchor_item_id and not attached_embedding:
        final_text = reply_text or "Fashion is all about self-expression! How can I help style your day?"
        _persist_message(
            user_id=user.id,
            thread_id=thread_id,
            user_message=body.message,
            assistant_message_id=message_id,
            assistant_content=final_text,
            outfit=None,
            attachment_image_path=body.attachment_image_path,
            now=now,
        )
        return ChatMessageResponse(
            thread_id=thread_id,
            message_id=message_id,
            role="assistant",
            outfit=None,
            text=final_text,
        )

    # ── Action B: Recommendation / Matching ─────────────────────────────────
    query_embedding: list[float] | None = None
    if body.anchor_item_id:
        anchor_embeddings = get_embeddings_by_ids(user_id=user.id, item_ids=[str(body.anchor_item_id)])
        query_embedding = anchor_embeddings.get(str(body.anchor_item_id))

    if query_embedding is None and attached_embedding is not None:
        query_embedding = attached_embedding

    if query_embedding is None:
        try:
            query_embedding = call_with_retry(embed_text, enhanced["search_query"])
        except Exception as exc:
            logger.error("Text embedding failed for chat message: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "error": {
                        "code": "AI_SERVICE_UNAVAILABLE",
                        "message": "The styling service is temporarily unavailable. Please try again.",
                    }
                },
            )

    vector_results = query_similar(
        user_id=user.id,
        query_embedding=query_embedding,
        top_k=20,
    )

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

    selected = call_with_retry(outfit_selector_service.select_outfit, candidates, query_embedding)

    if not selected:
        text_explanation = _NO_MATCH_TEXT
        _persist_message(
            user_id=user.id,
            thread_id=thread_id,
            user_message=body.message,
            assistant_message_id=message_id,
            assistant_content=text_explanation,
            outfit=None,
            attachment_image_path=body.attachment_image_path,
            now=now,
        )
        return ChatMessageResponse(
            thread_id=thread_id,
            message_id=message_id,
            role="assistant",
            outfit=None,
            text=text_explanation,
        )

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
        text_explanation = _NO_MATCH_TEXT
        _persist_message(
            user_id=user.id,
            thread_id=thread_id,
            user_message=body.message,
            assistant_message_id=message_id,
            assistant_content=text_explanation,
            outfit=None,
            attachment_image_path=body.attachment_image_path,
            now=now,
        )
        return ChatMessageResponse(
            thread_id=thread_id,
            message_id=message_id,
            role="assistant",
            outfit=None,
            text=text_explanation,
        )

    occasion = enhanced["constraints"].get("occasions", ["casual"])[0]
    outfit = OutfitRecommendation(
        title=_outfit_title(occasion, enhanced["intent"]),
        items=outfit_items,
    )

    commentary = reply_text or f"Here is a curated outfit from your closet for {occasion.title()}."
    _persist_message(
        user_id=user.id,
        thread_id=thread_id,
        user_message=body.message,
        assistant_message_id=message_id,
        assistant_content=commentary,
        outfit=outfit,
        attachment_image_path=body.attachment_image_path,
        now=now,
    )

    return ChatMessageResponse(
        thread_id=thread_id,
        message_id=message_id,
        role="assistant",
        outfit=outfit,
        text=commentary,
    )


# ── Item-Anchored Matching Route ──────────────────────────────────────────────


@router.post("/anchor", response_model=AnchorMatchResponse)
def anchor_match(body: AnchorMatchRequest, user: CurrentUser) -> AnchorMatchResponse:
    """Item-anchored matching: find complementary wardrobe items for an anchor piece."""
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

    anchor_embeddings = get_embeddings_by_ids(
        user_id=user.id, item_ids=[str(body.anchor_item_id)]
    )
    anchor_embedding = anchor_embeddings.get(str(body.anchor_item_id))

    matches: list[WardrobeItemOut] = []
    if anchor_embedding is not None:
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


# ── Internal Helpers ───────────────────────────────────────────────────────────


def _persist_message(
    user_id: str,
    thread_id: uuid.UUID,
    user_message: str,
    assistant_message_id: uuid.UUID,
    assistant_content: str,
    outfit: OutfitRecommendation | None,
    attachment_image_path: str | None,
    now: datetime,
) -> None:
    """Write user message & assistant message to chat_messages and update thread metadata."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO chat_messages (id, thread_id, user_id, role, content, attachment_image_path, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (str(uuid.uuid4()), str(thread_id), user_id, "user", user_message, attachment_image_path, now),
            )
            cur.execute(
                "INSERT INTO chat_messages (id, thread_id, user_id, role, content, outfit_json, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    str(assistant_message_id),
                    str(thread_id),
                    user_id,
                    "assistant",
                    assistant_content,
                    outfit.model_dump_json() if outfit else None,
                    now,
                ),
            )

            # Auto-update thread title if default
            title_text = user_message[:30] + "…" if len(user_message) > 30 else user_message
            cur.execute(
                "UPDATE chat_threads SET updated_at = %s, "
                "title = CASE WHEN title = 'New Styling Chat' THEN %s ELSE title END "
                "WHERE id = %s AND user_id = %s",
                (now, title_text, str(thread_id), user_id),
            )
        conn.commit()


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


def _get_user_preferences(user_id: str) -> dict[str, list[str]] | None:
    """Fetch user style preferences from user_preferences table for VLM context."""
    try:
        with get_connection() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT style_archetypes, favorite_colors, preferred_occasions
                    FROM user_preferences
                    WHERE user_id = %s
                    """,
                    (user_id,),
                )
                row = cur.fetchone()

        if not row:
            return None

        prefs = {
            "style_archetypes": row["style_archetypes"] or [],
            "favorite_colors": row["favorite_colors"] or [],
            "preferred_occasions": row["preferred_occasions"] or [],
        }
        if any(prefs.values()):
            return prefs
        return None
    except Exception as exc:
        logger.warning("Failed to fetch user preferences for chat context: %s", exc)
        return None
