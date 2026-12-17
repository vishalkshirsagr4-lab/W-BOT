-- Recoverable inbound processing and reminder delivery leases.
ALTER TABLE reminders ADD COLUMN processing_started_at TEXT;
ALTER TABLE reminders ADD COLUMN attempt_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE reminders ADD COLUMN last_error TEXT NOT NULL DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_reminders_processing
    ON reminders(status, processing_started_at);

CREATE TABLE IF NOT EXISTS message_receipts (
    external_message_id TEXT PRIMARY KEY,
    chat_id TEXT NOT NULL,
    sender_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'processing'
        CHECK (status IN ('processing', 'completed')),
    lease_until TEXT NOT NULL,
    response_body TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_message_receipts_lease
    ON message_receipts(status, lease_until);

ALTER TABLE notes ADD COLUMN external_action_id TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS idx_notes_external_action
    ON notes(external_action_id) WHERE external_action_id IS NOT NULL;

ALTER TABLE reminders ADD COLUMN external_action_id TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS idx_reminders_external_action
    ON reminders(external_action_id) WHERE external_action_id IS NOT NULL;

ALTER TABLE study_resources ADD COLUMN external_action_id TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS idx_resources_external_action
    ON study_resources(external_action_id) WHERE external_action_id IS NOT NULL;
