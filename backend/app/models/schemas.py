"""Pydantic request/response models — must stay in sync with openapi.yaml.

Every model here corresponds to a named schema in the OpenAPI contract.
Field names, types, and constraints must match the contract exactly.

Auth note: signup/login/refresh are handled by NeonDB Auth (Stack Auth).
This module only defines the UserOut schema read from neon_auth.users_sync.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


# ── Enums ──────────────────────────────────────────────────────────────────────


class GarmentCategory(str, Enum):
    top = "top"
    bottom = "bottom"
    dress = "dress"
    shoes = "shoes"
    accessory = "accessory"


class OccasionTag(str, Enum):
    work = "work"
    casual = "casual"
    formal = "formal"
    party = "party"
    sport = "sport"


class ProcessingStatus(str, Enum):
    processing = "processing"
    ready = "ready"
    failed = "failed"


class JobStatus(str, Enum):
    processing = "processing"
    complete = "complete"
    failed = "failed"


# ── Common ─────────────────────────────────────────────────────────────────────


class HealthResponse(BaseModel):
    status: str = "ok"


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Optional[list[ErrorDetail]] = None


class ErrorResponse(BaseModel):
    error: ErrorBody


# ── Auth ────────────────────────────────────────────────────────────────────────
# Signup / login / refresh are handled by NeonDB Auth (Stack Auth).
# The backend only reads user profile data from neon_auth.users_sync.


class UserOut(BaseModel):
    """User profile read from neon_auth.users_sync."""

    id: str  # Stack Auth user ID (e.g. "usr_abc123") — not a UUID
    email: EmailStr
    display_name: Optional[str] = None
    created_at: datetime


# ── Wardrobe ───────────────────────────────────────────────────────────────────


class WardrobeItemOut(BaseModel):
    id: uuid.UUID
    user_id: str  # Stack Auth user ID
    image_path: str
    status: ProcessingStatus
    category: Optional[GarmentCategory] = None
    occasion_tags: list[OccasionTag] = Field(default_factory=list)
    color: Optional[str] = None
    name: Optional[str] = None
    material: Optional[str] = None
    season: Optional[str] = None
    embedding_id: Optional[str] = None
    created_at: datetime


class WardrobeUploadResponse(BaseModel):
    item: WardrobeItemOut


class WardrobeListResponse(BaseModel):
    items: list[WardrobeItemOut]
    total: int
    limit: int
    offset: int


class WardrobeItemUpdateRequest(BaseModel):
    """Partial manual-override update. Only supplied fields are changed."""

    category: Optional[GarmentCategory] = None
    occasion_tags: Optional[list[OccasionTag]] = None
    color: Optional[str] = Field(default=None, max_length=50)
    name: Optional[str] = Field(default=None, max_length=120)
    material: Optional[str] = Field(default=None, max_length=60)
    season: Optional[str] = Field(default=None, max_length=30)


# ── Chat / Recommendation ──────────────────────────────────────────────────────


class ChatThreadOut(BaseModel):
    id: uuid.UUID
    user_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    snippet: Optional[str] = None


class ChatThreadListResponse(BaseModel):
    threads: list[ChatThreadOut]


class ChatMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    thread_id: Optional[uuid.UUID] = None
    anchor_item_id: Optional[uuid.UUID] = None
    attachment_image_path: Optional[str] = Field(default=None, max_length=500)


class OutfitItem(BaseModel):
    item_id: uuid.UUID
    image_path: str
    category: GarmentCategory


class OutfitRecommendation(BaseModel):
    title: str
    items: list[OutfitItem] = Field(min_length=1, max_length=4)


class ChatMessageOut(BaseModel):
    id: uuid.UUID
    thread_id: uuid.UUID
    role: str
    content: str
    attachment_image_path: Optional[str] = None
    outfit: Optional[OutfitRecommendation] = None
    created_at: datetime


class ChatThreadDetailResponse(BaseModel):
    thread: ChatThreadOut
    messages: list[ChatMessageOut]


class ChatAttachmentResponse(BaseModel):
    attachment_image_path: str


class ChatMessageResponse(BaseModel):
    thread_id: uuid.UUID
    message_id: uuid.UUID
    role: str = "assistant"
    outfit: Optional[OutfitRecommendation] = None  # None in no-match or chat-only case
    text: Optional[str] = None


class AnchorMatchRequest(BaseModel):
    anchor_item_id: uuid.UUID
    query: Optional[str] = Field(default=None, max_length=200)


class AnchorMatchResponse(BaseModel):
    anchor_item: WardrobeItemOut
    matches: list[WardrobeItemOut]


# ── Avatar ─────────────────────────────────────────────────────────────────────


class AvatarOut(BaseModel):
    id: uuid.UUID
    user_id: str  # Stack Auth user ID
    image_path: str
    label: Optional[str] = None
    is_default: bool
    created_at: datetime


class AvatarListResponse(BaseModel):
    avatars: list[AvatarOut]


# ── Visualize ──────────────────────────────────────────────────────────────────


class VisualizeRequest(BaseModel):
    outfit_item_ids: list[uuid.UUID] = Field(min_length=1, max_length=4)
    avatar_id: uuid.UUID


class VisualizeResponse(BaseModel):
    job_id: uuid.UUID
    status: JobStatus
    result_image_path: Optional[str] = None
    error_message: Optional[str] = None


# ── Saved Looks ───────────────────────────────────────────────────────────────


class SavedLookCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    outfit_item_ids: list[uuid.UUID] = Field(min_length=1, max_length=4)


class SavedLookOut(BaseModel):
    id: uuid.UUID
    user_id: str
    name: str
    cover_image_path: Optional[str] = None
    created_at: datetime
    items: list[WardrobeItemOut]


class SavedLookListResponse(BaseModel):
    saved_looks: list[SavedLookOut]


# ── User Preferences ──────────────────────────────────────────────────────────


class UserPreferencesOut(BaseModel):
    style_archetypes: list[str] = Field(default_factory=list)
    favorite_colors: list[str] = Field(default_factory=list)
    preferred_occasions: list[str] = Field(default_factory=list)
    updated_at: Optional[datetime] = None


class UserPreferencesUpdateRequest(BaseModel):
    style_archetypes: list[str] = Field(default_factory=list, max_length=20)
    favorite_colors: list[str] = Field(default_factory=list, max_length=30)
    preferred_occasions: list[str] = Field(default_factory=list, max_length=20)
