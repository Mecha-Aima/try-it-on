/**
 * TypeScript types mirroring the OpenAPI contract exactly.
 * Do not add fields here that are not in openapi.yaml.
 * Generated manually — keep in sync with the contract on breaking changes.
 */

// ── Enums ────────────────────────────────────────────────────────────────────

export type GarmentCategory = "top" | "bottom" | "dress" | "shoes" | "accessory";
export type OccasionTag = "work" | "casual" | "formal" | "party" | "sport";
export type ProcessingStatus = "processing" | "ready" | "failed";
export type JobStatus = "processing" | "complete" | "failed";

// ── Common ───────────────────────────────────────────────────────────────────

export interface HealthResponse {
  status: "ok";
}

export interface ErrorDetail {
  field: string;
  message: string;
}

export interface ErrorResponse {
  error: {
    code: string;
    message: string;
    details?: ErrorDetail[];
  };
}

// ── Auth ─────────────────────────────────────────────────────────────────────
// Note: signup/login/refresh are handled by NeonDB Auth (@stackframe/stack).
// This type is only for GET /auth/me.

export interface UserOut {
  id: string; // Stack Auth user ID (e.g. "usr_abc123")
  email: string;
  display_name: string | null;
  created_at: string; // ISO 8601
}

// ── Wardrobe ─────────────────────────────────────────────────────────────────

export interface WardrobeItemOut {
  id: string;
  user_id: string;
  image_path: string;
  status: ProcessingStatus;
  category: GarmentCategory | null;
  occasion_tags: OccasionTag[];
  color: string | null;
  name: string | null;
  material: string | null;
  season: string | null;
  embedding_id: string | null;
  created_at: string;
}

export interface WardrobeUploadResponse {
  item: WardrobeItemOut;
}

/** Partial update — only include fields the user actually changed. */
export interface WardrobeItemUpdateRequest {
  category?: GarmentCategory | null;
  occasion_tags?: OccasionTag[];
  color?: string | null;
  name?: string | null;
  material?: string | null;
  season?: string | null;
}

export interface WardrobeListResponse {
  items: WardrobeItemOut[];
  total: number;
  limit: number;
  offset: number;
}

// ── Chat / Recommendation ─────────────────────────────────────────────────────

export interface ChatThreadOut {
  id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  snippet: string | null;
}

export interface ChatThreadListResponse {
  threads: ChatThreadOut[];
}

export interface ChatMessageRequest {
  message: string;
  thread_id?: string | null;
  anchor_item_id?: string | null;
  attachment_image_path?: string | null;
}

export interface OutfitItem {
  item_id: string;
  image_path: string;
  category: GarmentCategory;
}

export interface OutfitRecommendation {
  title: string;
  items: OutfitItem[];
}

export interface ChatMessageOut {
  id: string;
  thread_id: string;
  role: "user" | "assistant";
  content: string;
  attachment_image_path: string | null;
  outfit: OutfitRecommendation | null;
  created_at: string;
}

export interface ChatThreadDetailResponse {
  thread: ChatThreadOut;
  messages: ChatMessageOut[];
}

export interface ChatAttachmentResponse {
  attachment_image_path: string;
}

export interface ChatMessageResponse {
  thread_id: string;
  message_id: string;
  role: "assistant";
  /** Null in no-match or chat-only case — `text` then carries the response. */
  outfit: OutfitRecommendation | null;
  text: string | null;
}

export interface AnchorMatchRequest {
  anchor_item_id: string;
  query?: string | null;
}

export interface AnchorMatchResponse {
  anchor_item: WardrobeItemOut;
  matches: WardrobeItemOut[];
}

// ── Avatar ────────────────────────────────────────────────────────────────────

export interface AvatarOut {
  id: string;
  user_id: string;
  image_path: string;
  label: string | null;
  is_default: boolean;
  created_at: string;
}

export interface AvatarListResponse {
  avatars: AvatarOut[];
}

// ── Visualize ─────────────────────────────────────────────────────────────────

export interface VisualizeRequest {
  outfit_item_ids: string[];
  avatar_id: string;
}

export interface VisualizeResponse {
  job_id: string;
  status: JobStatus;
  result_image_path: string | null;
  error_message: string | null;
}

// ── Saved Looks ──────────────────────────────────────────────────────────────

export interface SavedLookCreateRequest {
  name: string;
  outfit_item_ids: string[];
}

export interface SavedLookOut {
  id: string;
  user_id: string;
  name: string;
  cover_image_path: string | null;
  created_at: string;
  items: WardrobeItemOut[];
}

export interface SavedLookListResponse {
  saved_looks: SavedLookOut[];
}

// ── User Preferences ─────────────────────────────────────────────────────────

export interface UserPreferencesOut {
  style_archetypes: string[];
  favorite_colors: string[];
  preferred_occasions: string[];
  updated_at: string | null;
}

export interface UserPreferencesUpdateRequest {
  style_archetypes: string[];
  favorite_colors: string[];
  preferred_occasions: string[];
}
