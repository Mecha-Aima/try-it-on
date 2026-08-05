# Backend Implementation Backlog — Frontend/Backend Parity Gaps

**Date:** 2026-08-06
**Author:** AdaL (integration audit, Phase 1 close-out)
**TL;DR:** During Phase 1 integration, several fields/features exist in the frontend
(mock data or UI) with no corresponding backend route, DB column, or OpenAPI schema
entry. `wardrobe.name/material/season` + manual-override PATCH were closed in this
pass (see `openapi.yaml`, `002_wardrobe_overrides.sql`, `routes/wardrobe.py`). The
remaining gaps below are out of scope for Phase 1 and are logged here so they aren't
silently dropped going into Phase 2/3.

## Resolved in this pass
- ✅ `WardrobeItemOut.name/material/season` — added as nullable, user-editable-only
  columns (`002_wardrobe_overrides.sql`), exposed via `WardrobeItemOut` in
  `openapi.yaml`, and made editable via new `PATCH /wardrobe/items/{item_id}`.
- ✅ Manual override of auto-tagged `category`/`occasion_tags`/`color` — same PATCH
  endpoint, `WardrobeItemUpdateRequest` schema.
- ✅ Frontend `Wardrobe.tsx` now reads/writes real backend data instead of
  `prototypeData.ts`; `WardrobeUploader` is mounted; delete/edit call real endpoints.

## Open gaps (not yet implemented backend-side)

### 1. Saved Looks / outfit history
- **Frontend**: `frontend/src/pages/Saved.tsx`, `PrototypeSavedLook` in
  `prototypeData.ts` (fields: `name`, `date`, `items`, `coverImage`).
- **Gap**: No `saved_looks` table, no CRUD routes, no OpenAPI schema.
- **Suggested scope**: new table `saved_looks(id, user_id, name, cover_image_path,
  created_at)` + join table `saved_look_items(saved_look_id, wardrobe_item_id)`;
  `POST/GET/DELETE /saved-looks` routes. Natural fit for Phase 2 (ties into chat
  outfit recommendations — "save this outfit").

### 2. User style preferences
- **Frontend**: `frontend/src/pages/Profile.tsx` — `selectedStyle`, `favoriteColors`,
  `selectedOccasions`.
- **Gap**: No `user_preferences` table; nothing persisted server-side.
- **Suggested scope**: new table `user_preferences(user_id, style_archetypes[],
  favorite_colors[], preferred_occasions[])`; `GET/PUT /users/me/preferences`.
  Could feed the Phase 2 prompt-enhancer/selector as a personalization signal.

### 3. Chat "match %" and summary flag
- **Frontend**: `Chat.tsx`/`Home.tsx` render a `match` percentage (e.g. "94%") and a
  `summary` boolean per message bubble.
- **Gap**: `OutfitRecommendation`/`ChatMessageResponse` in `openapi.yaml` has no
  `match_score` or `summary` field; `chat_messages` table has no column for either.
- **Suggested scope**: add `match_score: number` (0-1 or 0-100, needs a decision) to
  `OutfitRecommendation`, computed by the Phase 2 outfit selector from vector
  similarity. `summary` is purely a frontend rendering concern — recommend NOT
  adding it server-side unless there's a real semantic distinction.

### 4. Visualize: background selection + side view
- **Frontend**: `Visualize.tsx` — `selectedBackground` ("Studio"/"Nature"), and UI
  expects a secondary "side view" result image.
- **Gap**: `VisualizeRequest`/`VisualizeResponse` in `openapi.yaml` have no
  `background` field, and `VisualizeResponse.result_image_path` is singular.
- **Suggested scope**: defer — CatVTON (Phase 3) may not support background
  compositing or multi-angle output at all; confirm against the CatVTON Space's
  actual capabilities before adding fields the try-on model can't fulfill. If
  supported, add `background: string | null` to `VisualizeRequest` and
  `result_image_paths: string[]` (rename, breaking change) to `VisualizeResponse`.

### 5. Avatar usage type (profile photo vs. try-on body photo)
- **Frontend**: implicit distinction between a "Profile Photo" and a "Body Photo".
- **Gap**: `avatars` table / `AvatarOut` schema has no `type`/`usage` field —
  all avatar rows are generic.
- **Suggested scope**: add `usage: 'profile' | 'tryon'` enum column to `avatars` and
  `AvatarOut`. Low complexity, but confirm with Developer 2 whether this distinction
  is still needed before Phase 3 avatar work starts (may have been a prototype-only
  idea that didn't survive to the real avatar flow design).

## Recommendation
Triage items 1–2 into Phase 2 planning (both are natural extensions of the chat/
recommendation work already scheduled there). Items 4–5 should be confirmed against
actual CatVTON/avatar UX decisions before committing schema changes — don't build
backend support for a frontend affordance that may get cut. Item 3 needs a product
decision on whether "match %" is meaningful with the real selector or was prototype
flavor text.
