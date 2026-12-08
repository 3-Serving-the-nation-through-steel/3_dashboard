BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS learning_session (
    session_key TEXT PRIMARY KEY CHECK (length(session_key) >= 16),
    alias TEXT NOT NULL,
    learner_group TEXT NOT NULL DEFAULT '미지정' CHECK (learner_group IN ('타 팀', '우리 팀', '미지정')),
    started_at TEXT NOT NULL DEFAULT (datetime('now', '+9 hours')),
    ended_at TEXT
);

CREATE TABLE IF NOT EXISTS learning_resume (
    session_key TEXT PRIMARY KEY REFERENCES learning_session(session_key) ON DELETE CASCADE,
    state_json TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0)
);

CREATE TABLE IF NOT EXISTS learning_access_code (
    access_code TEXT PRIMARY KEY NOT NULL CHECK (length(access_code) = 8),
    session_key TEXT NOT NULL UNIQUE REFERENCES learning_session(session_key) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS learning_activity (
    session_key TEXT PRIMARY KEY REFERENCES learning_session(session_key) ON DELETE CASCADE,
    group_name TEXT,
    last_activity_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS learning_report_review (
    session_key TEXT NOT NULL REFERENCES learning_session(session_key) ON DELETE CASCADE,
    case_id TEXT NOT NULL,
    submission_id TEXT NOT NULL,
    feedback TEXT NOT NULL,
    PRIMARY KEY (session_key, case_id, submission_id)
);

CREATE TABLE IF NOT EXISTS case_progress (
    session_key TEXT NOT NULL REFERENCES learning_session(session_key) ON DELETE CASCADE,
    case_id TEXT NOT NULL CHECK (case_id GLOB 'D[1-6]-[0-9][0-9][0-9][0-9][0-9]'),
    screen TEXT NOT NULL CHECK (screen IN ('A', 'B', 'C', 'D', 'E')),
    entered_at TEXT NOT NULL DEFAULT (datetime('now', '+9 hours')),
    PRIMARY KEY (session_key, case_id, screen)
);

CREATE TABLE IF NOT EXISTS judgment_submission (
    session_key TEXT NOT NULL REFERENCES learning_session(session_key) ON DELETE CASCADE,
    case_id TEXT NOT NULL CHECK (case_id GLOB 'D[1-6]-[0-9][0-9][0-9][0-9][0-9]'),
    judged_anomaly INTEGER NOT NULL CHECK (judged_anomaly IN (0, 1)),
    judged_type TEXT CHECK (judged_type IN ('Reduction', 'Electric', 'Bearing', 'WorkRoll')),
    submitted_at TEXT NOT NULL DEFAULT (datetime('now', '+9 hours')),
    PRIMARY KEY (session_key, case_id),
    CHECK (judged_anomaly = 1 OR judged_type IS NULL)
);

CREATE TABLE IF NOT EXISTS quiz_answer (
    session_key TEXT NOT NULL REFERENCES learning_session(session_key) ON DELETE CASCADE,
    quiz_id INTEGER NOT NULL CHECK (quiz_id >= 1),
    quiz_kind TEXT NOT NULL CHECK (quiz_kind IN ('사례', '사전', '사후')),
    chosen_index INTEGER NOT NULL CHECK (chosen_index >= 0),
    is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
    answered_at TEXT NOT NULL DEFAULT (datetime('now', '+9 hours')),
    PRIMARY KEY (session_key, quiz_id)
);

CREATE TABLE IF NOT EXISTS roll_watch_assessment (
    session_key TEXT NOT NULL REFERENCES learning_session(session_key) ON DELETE CASCADE,
    form TEXT NOT NULL CHECK (form IN ('A', 'B')),
    result_json TEXT NOT NULL,
    PRIMARY KEY (session_key, form)
);

CREATE VIEW IF NOT EXISTS v_session_summary AS
SELECT s.session_key, s.alias, s.learner_group, s.started_at, s.ended_at,
       (SELECT COUNT(DISTINCT case_id) FROM case_progress p WHERE p.session_key = s.session_key AND p.screen = 'E') AS cases_done,
       (SELECT ROUND(AVG(is_correct), 3) FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사전') AS pre_rate,
       (SELECT ROUND(AVG(is_correct), 3) FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사후') AS post_rate,
       (SELECT ROUND(AVG(is_correct), 3) FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사례') AS case_rate
FROM learning_session s;

COMMIT;
