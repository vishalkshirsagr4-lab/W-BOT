CREATE TABLE IF NOT EXISTS quiz_sessions (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    current_question_id TEXT REFERENCES quiz_questions(id) ON DELETE SET NULL,
    score INTEGER NOT NULL DEFAULT 0 CHECK (score >= 0),
    total_answered INTEGER NOT NULL DEFAULT 0 CHECK (total_answered >= 0),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_quiz_attempts_user_created
    ON quiz_attempts(user_id, created_at DESC);
