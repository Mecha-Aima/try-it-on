-- ── saved looks ──────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS saved_looks (
    id                UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           TEXT         NOT NULL,
    name              VARCHAR(120) NOT NULL,
    cover_image_path  VARCHAR(500),
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_saved_looks_user_id_created
    ON saved_looks (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS saved_look_items (
    saved_look_id      UUID        NOT NULL REFERENCES saved_looks(id) ON DELETE CASCADE,
    wardrobe_item_id   UUID        NOT NULL REFERENCES wardrobe_items(id) ON DELETE CASCADE,
    position           SMALLINT    NOT NULL,
    PRIMARY KEY (saved_look_id, wardrobe_item_id)
);

CREATE INDEX IF NOT EXISTS idx_saved_look_items_saved_look_id
    ON saved_look_items (saved_look_id, position);

-- ── user preferences ─────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS user_preferences (
    user_id               TEXT        PRIMARY KEY,
    style_archetypes      TEXT[]      NOT NULL DEFAULT '{}',
    favorite_colors       TEXT[]      NOT NULL DEFAULT '{}',
    preferred_occasions   TEXT[]      NOT NULL DEFAULT '{}',
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
