CREATE TABLE IF NOT EXISTS cricket_alert_subscriptions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    team_name TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, team_name)
);

CREATE INDEX IF NOT EXISTS idx_cricket_subscriptions_active
    ON cricket_alert_subscriptions(active, team_name);
