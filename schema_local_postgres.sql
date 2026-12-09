-- schema_local_postgres.sql v0.2 : 학습 기록 DB (외부 Postgres, Neon) · B안
-- 원본: tools/schema_local.sql (build_db v0.3.3과 짝, SQLite local.db)
-- 작성: 2026-12-06 현수(PL) · WBS R.10 · 로컬 PostgreSQL 16에서 생성·제약·뷰 시험 통과
-- 실행: Neon 콘솔 SQL Editor에 통째로 붙여 넣고 Run. 여러 번 실행해도 안전 (IF NOT EXISTS / OR REPLACE)
--
-- 1부  학습 기록 4개 테이블 + 요약 뷰 : schema_local.sql과 같은 이름·같은 규칙
-- 2부  만족도 테이블 [PM 승인 대상, DB 설계서 v0.4] : 교육 프로그램 정의서 7장
-- 3부  LMS·효과 측정 뷰 : 관리자 화면·이수 판정·사전/사후 집계용 (읽기 전용)
--
-- SQLite → Postgres 바꾼 곳: 시각 기본값(한국 시각 문자열로 고정), case_id 검사(GLOB → 정규식). 나머지는 같은 뜻.

-- ===== 1부 =====
CREATE TABLE IF NOT EXISTS learning_session (
  session_key   TEXT PRIMARY KEY CHECK (length(session_key) >= 16),
  alias         TEXT NOT NULL,
  learner_group TEXT NOT NULL DEFAULT '미지정' CHECK (learner_group IN ('타 팀', '우리 팀', '미지정')),
  started_at    TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD HH24:MI:SS'),
  ended_at      TEXT
);

-- 학습 코드로 마지막 화면과 저장한 학습 상태를 복원한다.
CREATE TABLE IF NOT EXISTS learning_resume (
  session_key TEXT PRIMARY KEY REFERENCES learning_session(session_key) ON DELETE CASCADE,
  state_json  TEXT NOT NULL,
  revision    INTEGER NOT NULL CHECK (revision > 0)
);

CREATE TABLE IF NOT EXISTS learning_access_code (
  access_code TEXT PRIMARY KEY CHECK (length(access_code) = 8),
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
  session_key  TEXT NOT NULL REFERENCES learning_session(session_key) ON DELETE CASCADE,
  case_id      TEXT NOT NULL CHECK (case_id ~ '^D[1-6]-[0-9]{5}$'),
  screen       TEXT NOT NULL CHECK (screen IN ('A', 'B', 'C', 'D', 'E')),
  entered_at   TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD HH24:MI:SS'),
  PRIMARY KEY (session_key, case_id, screen)
);

CREATE TABLE IF NOT EXISTS judgment_submission (
  session_key     TEXT NOT NULL REFERENCES learning_session(session_key) ON DELETE CASCADE,
  case_id         TEXT NOT NULL CHECK (case_id ~ '^D[1-6]-[0-9]{5}$'),
  judged_anomaly  INTEGER NOT NULL CHECK (judged_anomaly IN (0, 1)),
  judged_type     TEXT CHECK (judged_type IN ('Reduction', 'Electric', 'Bearing', 'WorkRoll')),
  submitted_at    TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD HH24:MI:SS'),
  PRIMARY KEY (session_key, case_id),
  CHECK (judged_anomaly = 1 OR judged_type IS NULL)
);

CREATE TABLE IF NOT EXISTS quiz_answer (
  session_key   TEXT NOT NULL REFERENCES learning_session(session_key) ON DELETE CASCADE,
  quiz_id       INTEGER NOT NULL CHECK (quiz_id >= 1),
  quiz_kind     TEXT NOT NULL CHECK (quiz_kind IN ('사례', '사전', '사후')),
  chosen_index  INTEGER NOT NULL CHECK (chosen_index >= 0),
  is_correct    INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
  answered_at   TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD HH24:MI:SS'),
  PRIMARY KEY (session_key, quiz_id)
);

CREATE OR REPLACE VIEW v_session_summary AS
SELECT s.session_key, s.alias, s.learner_group, s.started_at, s.ended_at,
       (SELECT COUNT(DISTINCT case_id) FROM case_progress p WHERE p.session_key = s.session_key AND p.screen = 'E') AS cases_done,
       (SELECT ROUND(AVG(is_correct), 3) FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사전') AS pre_rate,
       (SELECT ROUND(AVG(is_correct), 3) FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사후') AS post_rate,
       (SELECT ROUND(AVG(is_correct), 3) FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사례') AS case_rate
FROM learning_session s;

-- ===== 2부 : 만족도 [PM 승인 대상] =====
CREATE TABLE IF NOT EXISTS survey_answer (
  session_key  TEXT NOT NULL REFERENCES learning_session(session_key) ON DELETE CASCADE,
  item_no      INTEGER NOT NULL CHECK (item_no BETWEEN 1 AND 4),      -- 1~3 점수 문항(5점), 4 자유 의견
  score        INTEGER CHECK (score BETWEEN 1 AND 5),
  comment      TEXT,
  answered_at  TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD HH24:MI:SS'),
  PRIMARY KEY (session_key, item_no),
  CHECK ((item_no <= 3 AND score IS NOT NULL) OR (item_no = 4 AND comment IS NOT NULL))
);

-- ===== 3부 : LMS·효과 측정 뷰 =====
-- 학습자 1명 = 1행. 이수 판정(N개 중 M개)은 기준값이 바뀔 수 있어 앱에서 이 값으로 계산한다.
CREATE OR REPLACE VIEW v_lms_learner AS
SELECT s.session_key, s.alias, s.learner_group, s.started_at, s.ended_at,
       GREATEST(s.started_at,
                COALESCE((SELECT MAX(entered_at)   FROM case_progress p       WHERE p.session_key = s.session_key), s.started_at),
                COALESCE((SELECT MAX(answered_at)  FROM quiz_answer q         WHERE q.session_key = s.session_key), s.started_at),
                COALESCE((SELECT MAX(submitted_at) FROM judgment_submission j WHERE j.session_key = s.session_key), s.started_at)) AS last_activity_at,
       (SELECT COUNT(DISTINCT case_id) FROM case_progress p WHERE p.session_key = s.session_key)                    AS cases_visited,
       (SELECT COUNT(DISTINCT case_id) FROM case_progress p WHERE p.session_key = s.session_key AND p.screen = 'E') AS cases_done,
       (SELECT COUNT(*) FROM judgment_submission j WHERE j.session_key = s.session_key)                              AS practice_submitted,
       (SELECT COUNT(*)                     FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사전') AS pre_answered,
       (SELECT COALESCE(SUM(is_correct), 0) FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사전') AS pre_correct,
       (SELECT COUNT(*)                     FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사후') AS post_answered,
       (SELECT COALESCE(SUM(is_correct), 0) FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사후') AS post_correct,
       (SELECT COUNT(*)                     FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사례') AS case_answered,
       (SELECT COALESCE(SUM(is_correct), 0) FROM quiz_answer q WHERE q.session_key = s.session_key AND q.quiz_kind = '사례') AS case_correct,
       (SELECT ROUND(AVG(score), 2) FROM survey_answer v WHERE v.session_key = s.session_key AND v.item_no <= 3)     AS survey_avg
FROM learning_session s;

-- 문항별 정답률 (참여 구분별). 목표별(L1~L8) 정답률은 앱에서 quiz_id → 목표로 묶는다.
CREATE OR REPLACE VIEW v_lms_quiz_item AS
SELECT q.quiz_id, q.quiz_kind, s.learner_group,
       COUNT(*) AS answered, SUM(q.is_correct) AS correct, ROUND(AVG(q.is_correct), 3) AS correct_rate
FROM quiz_answer q JOIN learning_session s ON s.session_key = q.session_key
GROUP BY q.quiz_id, q.quiz_kind, s.learner_group;

-- 효과 측정 요약 (참여 구분별). 점수 변화는 사전·사후를 모두 푼 사람만 센다.
CREATE OR REPLACE VIEW v_lms_effect AS
SELECT learner_group,
       COUNT(*)                                                      AS learners,
       SUM(CASE WHEN pre_answered > 0 AND post_answered > 0 THEN 1 ELSE 0 END) AS paired,
       ROUND(AVG(CASE WHEN pre_answered > 0 AND post_answered > 0 THEN pre_correct  END), 2) AS pre_avg_correct,
       ROUND(AVG(CASE WHEN pre_answered > 0 AND post_answered > 0 THEN post_correct END), 2) AS post_avg_correct,
       SUM(CASE WHEN pre_answered > 0 AND post_answered > 0 AND post_correct >  pre_correct THEN 1 ELSE 0 END) AS improved,
       SUM(CASE WHEN pre_answered > 0 AND post_answered > 0 AND post_correct =  pre_correct THEN 1 ELSE 0 END) AS same,
       SUM(CASE WHEN pre_answered > 0 AND post_answered > 0 AND post_correct <  pre_correct THEN 1 ELSE 0 END) AS declined,
       ROUND(AVG(survey_avg), 2)                                     AS survey_avg
FROM v_lms_learner
GROUP BY learner_group;

-- ROLL WATCH의 기존 A·B형 평가 결과를 함께 보관한다.
CREATE TABLE IF NOT EXISTS roll_watch_assessment (
  session_key TEXT NOT NULL REFERENCES learning_session(session_key) ON DELETE CASCADE,
  form        TEXT NOT NULL CHECK (form IN ('A', 'B')),
  result_json TEXT NOT NULL,
  PRIMARY KEY (session_key, form)
);
