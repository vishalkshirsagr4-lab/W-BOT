CREATE TABLE IF NOT EXISTS study_resources (
    id TEXT PRIMARY KEY,
    uploader_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subject TEXT NOT NULL,
    title TEXT NOT NULL,
    resource_url TEXT NOT NULL,
    resource_type TEXT NOT NULL DEFAULT 'note'
        CHECK (resource_type IN ('note', 'pdf', 'pyq', 'video', 'link')),
    tags TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_study_resources_subject
    ON study_resources(subject, created_at DESC);

CREATE TABLE IF NOT EXISTS quiz_questions (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    question TEXT NOT NULL,
    option_a TEXT NOT NULL,
    option_b TEXT NOT NULL,
    option_c TEXT NOT NULL,
    option_d TEXT NOT NULL,
    correct_option TEXT NOT NULL CHECK (correct_option IN ('A', 'B', 'C', 'D')),
    explanation TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS quiz_attempts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question_id TEXT NOT NULL REFERENCES quiz_questions(id) ON DELETE CASCADE,
    selected_option TEXT CHECK (selected_option IN ('A', 'B', 'C', 'D')),
    is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, question_id)
);

INSERT OR IGNORE INTO quiz_questions
(id, category, question, option_a, option_b, option_c, option_d, correct_option, explanation)
VALUES
('quiz-python-001','Programming','Which language is widely used for AI and data science?','HTML','Python','CSS','XML','B','Python has a rich ecosystem for AI, machine learning and data analysis.'),
('quiz-dbms-001','DBMS','Which SQL command retrieves data from a table?','INSERT','UPDATE','SELECT','DELETE','C','SELECT is used to retrieve rows from database tables.'),
('quiz-network-001','Networking','What does IP stand for in computer networking?','Internet Protocol','Internal Program','Input Process','Interface Port','A','IP means Internet Protocol; it helps address and route packets.');
