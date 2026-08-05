-- Migration 001: Initial schema
-- User identity is managed by NeonDB Auth (neon_auth.users_sync).
-- This migration creates only the application-level tables; the users
-- table is intentionally omitted — use neon_auth.users_sync as the
-- authoritative user record instead.
--
-- Run once: psql $DATABASE_URL -f 001_initial.sql

-- ── wardrobe_items ─────────────────────────────────────────────────────────────
-- user_id is a TEXT foreign key matching neon_auth.users_sync.id
-- (Stack Auth IDs are strings, not UUIDs, e.g. "usr_abc123")
CREATE TABLE IF NOT EXISTS wardrobe_items (
    id            UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       TEXT         NOT NULL,
    image_path    VARCHAR(500) NOT NULL,
    status        VARCHAR(20)  NOT NULL DEFAULT 'processing'
                               CHECK (status IN ('processing', 'ready', 'failed')),
    category      VARCHAR(20)  CHECK (category IN ('top', 'bottom', 'dress', 'shoes', 'accessory')),
    occasion_tags TEXT[]       NOT NULL DEFAULT '{}',
    color         VARCHAR(50),
    embedding_id  VARCHAR(255),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_wardrobe_items_user_id ON wardrobe_items (user_id);
CREATE INDEX IF NOT EXISTS idx_wardrobe_items_user_category
    ON wardrobe_items (user_id, category)
    WHERE category IS NOT NULL;

-- ── chat_messages ──────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS chat_messages (
    id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     TEXT        NOT NULL,
    role        VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant')),
    content     TEXT        NOT NULL,
    outfit_json JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_messages_user_id_created
    ON chat_messages (user_id, created_at DESC);

-- ── avatars ────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS avatars (
    id          UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     TEXT         NOT NULL,
    image_path  VARCHAR(500) NOT NULL,
    label       VARCHAR(64),
    is_default  BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_avatars_user_id ON avatars (user_id);
