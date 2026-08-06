-- Migration 003: Persist async visualization jobs for Phase 3 polling.

CREATE TABLE IF NOT EXISTS visualize_jobs (
    id                UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           TEXT         NOT NULL,
    status            VARCHAR(20)  NOT NULL
                                   CHECK (status IN ('processing', 'complete', 'failed')),
    result_image_path VARCHAR(500),
    error_message     TEXT,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_visualize_jobs_user_id_created
    ON visualize_jobs (user_id, created_at DESC);
