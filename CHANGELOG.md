# Changelog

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
