# Changelog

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
