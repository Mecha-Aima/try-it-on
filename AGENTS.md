# AGENTS.md

This file provides guidance to agents (i.e., ADAL) when working with code in this repository.

## Project Summary

Mobile-first web app: user photographs their wardrobe, an AI stylist chats with them to recommend
outfits from their own closet, and CatVTON generates a photorealistic image of them wearing the
result. Zero paid model APIs — everything runs on open-source Hugging Face hosted inference.

Full product/architecture rationale lives in `docs/context-doc.md` (product, competitive analysis,
model choices) and `docs/dev-spec.md` (CatVTON vs IDM-VTON decision, 3-developer contract split,
phased plan). Read those before making architecture-level changes — model/stack decisions there are
already settled; don't re-derive them.

**Status**: Phase 0 (scaffolding) is complete. Auth, DB schema, OpenAPI contract, and AI-interface
stubs exist; AI routes currently call **stub implementations**, not real models (see below).

## Repo Layout

```
backend/    FastAPI app (Python 3.13, venv at backend/.venv)
frontend/   React 19 + Vite + TS, Stack Auth client
openapi.yaml   Frozen API contract — source of truth for both sides
docs/       Product/dev spec docs (read-only reference, do not treat as living docs)
```

## Essential Commands

### Backend (`backend/`)
```bash
cd backend && source .venv/bin/activate   # ALWAYS activate venv first — psycopg2/chromadb are venv-local
uvicorn app.main:app --reload             # dev server → http://localhost:8000/docs
python -m pytest tests/ -q                # run all tests
python -m pytest tests/test_stubs.py -v   # single file
python -m pytest tests/ -k test_name      # single test
```
- Env vars come from `backend/.env` (copy from `backend/.env.example`). Required: `DATABASE_URL`,
  `NEON_AUTH_JWKS_URL`, `CHROMA_PATH`, `UPLOAD_DIR`.
- Apply DB migrations directly with `psql` (there is no migration runner):
  `psql "$DATABASE_URL" -f app/db/migrations/001_initial.sql`

### Frontend (`frontend/`)
```bash
cd frontend
npm run dev       # Vite dev server
npm run build     # tsc -b && vite build
npm run lint       # oxlint
```
- Env vars in `frontend/.env` (copy from `frontend/.env.example`): `VITE_STACK_PROJECT_ID`,
  `VITE_STACK_PUBLISHABLE_CLIENT_KEY`, `VITE_API_BASE_URL`.

## Critical Gotchas

- **`psycopg2-binary` and `chromadb` fail to build from source on Apple Silicon** if pip tries a
  source build. Always install with `pip install psycopg2-binary --only-binary=all`. Use
  `chromadb>=1.0.0,<2.0.0` — 1.x ships prebuilt ARM64 wheels (older 0.x pulls `chroma-hnswlib`,
  which needs a working C++ toolchain and fails).
- **Backend never issues or hashes passwords.** Auth is fully delegated to NeonDB Auth (Stack Auth).
  The backend only *verifies* JWTs via JWKS (`app/auth_utils.py` + `app/dependencies.py`) and reads
  user profiles from the `neon_auth.users_sync` view NeonDB maintains automatically — never write to
  that view, and don't add a `password_hash` column or `/auth/signup`/`/auth/login` endpoints.
- **`psql` connects to your local Postgres by default if you don't pass the full URL** — always pass
  the full `DATABASE_URL` (with `?sslmode=require`) as the connection string, not flags.
- **Uvicorn's `[standard]` extras and other bracketed pip extras get mangled by zsh globbing** if
  unquoted — always quote them: `pip install "uvicorn[standard]"`.

## Non-Obvious Architecture

### The AI interface boundary (most important pattern in this repo)
Backend orchestration code (routes) **never calls an AI model directly** — it only calls through
4 `Protocol` interfaces defined in `backend/app/ai/interfaces.py`:
- `segment_and_embed(image_bytes) -> list[SegmentAndEmbedResult]`
- `select_outfit(candidates, query_embedding) -> list[OutfitCandidate]`
- `enhance_prompt(user_text) -> EnhancedPrompt`
- `generate_tryon(avatar_image, outfit_images) -> bytes`

`backend/app/ai/stubs.py` implements all four with pure-Python fixed sample data (no model calls,
no network). Routes are wired against the stubs today. **When implementing a real AI service, add a
new class satisfying the same `Protocol` and swap the dependency injection point — do not change
route/orchestration code.** This is the whole point of the abstraction; bypassing it defeats the
parallel-development strategy the codebase is built around (see `docs/dev-spec.md` §3).

### Data flow pipelines (span multiple files — not obvious from single-file reads)
- **Upload**: `routes/wardrobe.py` → `ai.stubs.segment_and_embed` → crop+embedding+tags →
  `db/vector.py` (ChromaDB, keyed by `user_id`+`item_id`) + `db/neon.py` (Postgres metadata row).
- **Chat/recommend**: `routes/chat.py` → `ai.stubs.enhance_prompt` (intent: `full_outfit` vs
  `anchor_match`) → vector similarity search in ChromaDB → `ai.stubs.select_outfit` (category-aware:
  no duplicate slots, dress excludes top+bottom) → outfit response.
- **Visualize**: `routes/visualize.py` → outfit images + avatar bytes → `ai.stubs.generate_tryon` →
  PNG bytes returned to frontend.

### Auth flow
Frontend Stack Auth SDK (`frontend/src/stack.ts`) handles signup/login/session entirely client-side
and issues JWTs. Every protected backend route depends on `CurrentUser` (`app/dependencies.py`),
which verifies the JWT against NeonDB's JWKS endpoint (cached 5 min, `app/auth_utils.py`) and looks
up the user row in `neon_auth.users_sync`. There is no backend-owned session state.

### Contract-first development
`openapi.yaml` is the frozen contract both frontend and backend build against — treat any change to
it as a breaking change requiring coordination, not a silent edit. `backend/tests/test_openapi.py`
validates the spec itself; keep it passing after any contract edit.

## Key Entry Points

- Backend app: `backend/app/main.py` (mounts routers, CORS, `/uploads` static, `/health`)
- Backend config: `backend/app/config.py` (Pydantic Settings from `.env`)
- AI protocols/stubs: `backend/app/ai/interfaces.py`, `backend/app/ai/stubs.py`
- DB: `backend/app/db/neon.py` (Postgres pool), `backend/app/db/vector.py` (ChromaDB), migration SQL
  in `backend/app/db/migrations/`
- Frontend entry: `frontend/src/main.tsx` → `frontend/src/App.tsx` (routing shell), pages in
  `frontend/src/pages/`
- API contract: `openapi.yaml` (root)
