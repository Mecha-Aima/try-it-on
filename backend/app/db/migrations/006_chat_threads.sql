-- Migration 006: Chat Threads and Message Attachments

CREATE TABLE IF NOT EXISTS chat_threads (
    id          UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     TEXT         NOT NULL,
    title       VARCHAR(255) NOT NULL DEFAULT 'New Styling Chat',
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_threads_user_updated
    ON chat_threads (user_id, updated_at DESC);

-- Add thread_id and attachment_image_path to chat_messages if they do not exist
ALTER TABLE chat_messages
    ADD COLUMN IF NOT EXISTS thread_id UUID REFERENCES chat_threads(id) ON DELETE CASCADE,
    ADD COLUMN IF NOT EXISTS attachment_image_path VARCHAR(500);

CREATE INDEX IF NOT EXISTS idx_chat_messages_thread_created
    ON chat_messages (thread_id, created_at ASC)
    WHERE thread_id IS NOT NULL;

-- Backfill orphaned messages into a default thread per user if any exist
DO $$
DECLARE
    u_id TEXT;
    t_id UUID;
BEGIN
    FOR u_id IN SELECT DISTINCT user_id FROM chat_messages WHERE thread_id IS NULL LOOP
        INSERT INTO chat_threads (user_id, title)
        VALUES (u_id, 'Styling Chat')
        RETURNING id INTO t_id;

        UPDATE chat_messages
        SET thread_id = t_id
        WHERE user_id = u_id AND thread_id IS NULL;
    END LOOP;
END $$;
