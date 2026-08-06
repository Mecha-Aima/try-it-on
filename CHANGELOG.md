# Changelog

## [Phase 2] - Conversational Recommendation (Developers 1 + 2 + 3) — Complete

### Added
- **VLM Prompt Enhancement** (`app/ai/vlm.py`): `RealPromptEnhancerService` calls hosted `Qwen/Qwen2-VL-2B-Instruct` via `huggingface_hub.InferenceClient.chat_completion` with a strict JSON contract (`search_query`, `intent` full_outfit|anchor_match, `constraints.occasions`). Falls back to the keyword stub on any transport/parse failure so chat never hard-fails on a model outage.
- **Text Embedding** (`app/ai/embeddings.py`): `embed_text()` reuses the local Marqo-FashionSigLIP (open_clip `encode_text`) — same model that embeds wardrobe images at upload, so text↔image similarity shares one 768-dim space.
- **Category-Aware Selector** (`app/ai/selector.py`): `RealOutfitSelectorService` ranks candidates by retrieval similarity and greedily fills slots (one top XOR dress, one bottom unless dress, one shoes, one accessory; 1–4 items).
- **Item-Anchored Matching**: `db/vector.py::get_embeddings_by_ids` retrieves the anchor item's stored image embedding to drive complementary-category search (no extra model call); `routes/chat.py` constrains retrieval per category and excludes the anchor itself.
- **Chat Orchestration**: `routes/chat.py` chains VLM → text-embed → ChromaDB search → selector → outfit, all retry-wrapped via `call_with_retry`. No-match returns `outfit: null` + explanatory `text` (contract amendment). 503 with `AI_SERVICE_UNAVAILABLE` when the text encoder is down.
- **Frontend Chat UI** (`pages/Chat.tsx` + `api/chat.ts`): rewired from `prototypeData` to real `/chat/message` and `/chat/anchor`. Rich outfit cards render real item thumbnails; item-anchored mode via attach-item chip + wardrobe picker grid; loading/typing, error, and empty states; Visualize button passes outfit item IDs via router state.

### Contract amendment (flagged)
- `ChatMessageResponse.outfit` is now **nullable** (`openapi.yaml`, `schemas.py`, `types/api.ts`): `null` in the no-match case, which the original contract could not represent. All paths/methods unchanged — backward compatible.

### Tests (all real, no mocks)
- `tests/test_phase2_services.py` (12): real selector algorithm, VLM JSON parser, **live** Qwen2-VL endpoint contract test, **live** SigLIP 768-dim unit-vector test.
- `tests/test_chat_pipeline.py` (5): real e2e against NeonDB + ChromaDB — full-outfit, item-anchored (anchor category excluded), anchor 404, no-match null-outfit. Fixture purges prior-run vectors and blocks on index visibility to stay deterministic.
- Fixed cross-file 401 pollution: `test_real_integration.py` auth override moved from module scope into a per-test fixture.
- **Full suite: 69 passed.** Frontend `npm run build` + `npm run lint` green.

### Next steps (Phase 3)
- Swap `StubTryOnService` for a real CatVTON service (`zhengchong/CatVTON` Space) behind `generate_tryon`; avatar upload + "last used avatar" persistence; visualize endpoint + avatar picker modal + try-on result screen.
- Deferred backlog items to consider for Phase 3+: `match_score` on outfits, chat-history GET endpoint, saved-looks table.

---

## [Phase 1] - Segmentation & FashionCLIP Embedding (Developer 3) — Complete

### Added
- **SegFormer Clothes Segmentation**: Implemented `RealSegmentationService` integrating `mattmdjaga/segformer_b2_clothes`. Decodes binary masks to isolate garment crops on white canvases with bounding-box padding.
- **Noise Filtering & Artifact Elimination**: Implemented confidence score thresholding (`score >= 0.35`), bounding-box area filtering (`area_ratio >= 0.015`), single-item photo protection (filtering noise fragments $< 5\%$ area), and category consolidation to eliminate button, shadow, and background speck crops.
- **FashionCLIP Visual Feature Embedding**: Integrated `patrickjohncyh/fashion-clip` for generating unit-normalized 512-dimensional visual feature vectors directly from raw crop images.
- **Auto-Tagging & Color Extraction**: Built dominant RGB color extraction (excluding white canvas background) and category/color rule engines to infer occasion tags (`work`, `casual`, `formal`, `party`, `sport`) matching the OpenAPI contract.
- **AI Testing Studio (`/test-ai`)**: Added `/test-ai` interactive manual testing page and `/api/test-ai/process` endpoint displaying crop thumbnails, auto-tags, FashionCLIP embedding previews, and pairwise cosine similarity comparison tables.
- **Direct Single-Item Mode**: Added `bypass_segformer` mode toggle on `/test-ai` to evaluate raw FashionCLIP embeddings directly on single-item product photos without SegFormer auto-cropping.

---

## [Phase 0] - Scaffolding & Foundations — Complete

### Added
- **OpenAPI 3.0 Contract**: Defined contract for Health, Auth (`/auth/me`), Wardrobe (`/wardrobe/upload`, `/wardrobe/items`), Chat (`/chat/message`, `/chat/anchor`), Avatar (`/avatar/upload`), and Visualize (`/visualize`).
- **AI Protocols & Stubs**: Implemented 4 Python Protocols (`SegmentationService`, `OutfitSelectorService`, `PromptEnhancerService`, `TryOnService`) backed by pure-Python stub implementations.
- **NeonDB Migration**: Created `001_initial.sql` with tables (`wardrobe_items`, `chat_messages`, `avatars`) and indexes linked to Neon Auth user IDs (`user_id TEXT`).
- **ChromaDB Vector Store**: Set up `wardrobe_embeddings` collection with local persistence (`chromadb>=1.0.0`).
- **Frontend Navigation Shell**: React + Vite + TypeScript sitemap with 6 page shells (`Home`, `Wardrobe`, `Chat`, `Visualize`, `Profile`, `Auth`) and bottom navigation bar.
- **Neon Managed Auth Integration**: Replaced legacy `@stackframe/stack` with `@neondatabase/auth`. Configured JWKS verification on the backend (`NEON_AUTH_JWKS_URL`) and `authClient` on the frontend (`VITE_NEON_AUTH_URL`).

### Deferred / Incomplete (Deferred to Phase 1+)
- **Live Auth Providers & User Signup/Login**: Live authentication flows (configuring social OAuth providers, email verification, and session persistence in Neon Auth UI) are deferred to Phase 1+. In Phase 0, auth interfaces and guards are fully scaffolded with stubs and types ready for integration.
