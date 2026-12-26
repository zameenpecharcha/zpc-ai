CREATE SCHEMA IF NOT EXISTS zpc_ai;

-- One row per post that the AI classified as SELL, BUY, RENT, or INVEST.
CREATE TABLE IF NOT EXISTS zpc_ai.post_notification_history (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    post_id          TEXT NOT NULL UNIQUE,
    user_id          TEXT NOT NULL,
    post_title       TEXT,
    post_message     TEXT,
    category         TEXT NOT NULL,
    city             TEXT,
    locality         TEXT,
    summary          TEXT,
    email_subject    TEXT,
    email_body       TEXT,
    push_message     TEXT,
    recipient_count  INTEGER NOT NULL DEFAULT 0,
    emails_sent      INTEGER NOT NULL DEFAULT 0,
    recipient_emails TEXT[] NOT NULL DEFAULT '{}',
    recipients       JSONB NOT NULL DEFAULT '[]'::jsonb,
    status           TEXT NOT NULL,
    reason           TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_post_notification_history_user
    ON zpc_ai.post_notification_history (user_id);
CREATE INDEX IF NOT EXISTS idx_post_notification_history_created
    ON zpc_ai.post_notification_history (created_at DESC);
