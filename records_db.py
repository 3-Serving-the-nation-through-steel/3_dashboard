"""ROLL WATCH records stored in PostgreSQL or in the local SQLite database."""
from contextlib import closing, contextmanager
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import StringIO
import json
from os import getenv, name as os_name
from pathlib import Path
import re
from secrets import choice
import sqlite3
from string import ascii_uppercase, digits
from tempfile import TemporaryDirectory
from uuid import uuid4

from sqlalchemy import String, bindparam, create_engine, event, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError
from app_logging import describe_db_error, get_logger

logger = get_logger("records_db")


ACCESS_CODE_PATTERN = re.compile(r"[A-Z][0-9]{6}")
LEGACY_ACCESS_CODE_PATTERN = re.compile(r"[0-9A-HJ-KM-NP-Z]{8}")
# Reserve a prefix for seven-character codes in the existing eight-character column.
ACCESS_CODE_PREFIX = ":"
LOCAL_SCHEMA = Path(__file__).with_name("schema_local.sql")
TRAINING_GROUP = "COALESCE(activity.group_name, learner.learner_group)"
TRAINING_SCOPE = f"(:all_learners = 1 OR {TRAINING_GROUP} IN :groups)"
TRAINING_GROUPS_PARAM = bindparam("groups", expanding=True, type_=String())
TRAINING_SESSION_IDS = f"""
    SELECT learner.session_key FROM learning_session learner
    LEFT JOIN learning_activity activity USING (session_key)
    WHERE {TRAINING_SCOPE}
"""


def _training_scope_params(groups):
    return {"all_learners": int(groups is None), "groups": groups or ()}


def report_submission_id(report):
    if "submission_id" in report:
        return report["submission_id"]
    legacy = json.dumps([report["judgment"], report["memo"]], ensure_ascii=False)
    return sha256(legacy.encode()).hexdigest()


class RecordsError(RuntimeError):
    """A records operation failed. The message is safe to display in the app."""


def _seed_local_records(path, seed_path):
    if path.exists() or seed_path is None or not seed_path.is_file():
        return
    with TemporaryDirectory(dir=path.parent) as temporary:
        copy = Path(temporary) / "records.db"
        with (
            closing(sqlite3.connect(seed_path.resolve().as_uri() + "?mode=ro", uri=True)) as seed,
            closing(sqlite3.connect(copy)) as destination,
        ):
            seed.backup(destination)
        try:
            if os_name == "nt":
                copy.rename(path)
            else:
                path.hardlink_to(copy)
        except FileExistsError:
            # Another server process already initialized the records file.
            pass


@st.cache_resource
def local_engine(path, seed_path=None, *, schema=None):
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    _seed_local_records(path, seed_path)
    if schema is None:
        schema = LOCAL_SCHEMA.read_text(encoding="utf-8")
    with closing(sqlite3.connect(path, timeout=15)) as database:
        database.executescript(schema)

    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        connect_args={"timeout": 15},
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys = ON")

    return engine


def local_records_forced():
    """로컬에서 팀 외부 DB 대신 로컬 SQLite를 쓸지 (UAT 4차: 로컬 실행이 느리고 시험 기록이 팀 DB에 남던 문제).

    실행할 때 환경변수 ROLL_WATCH_LOCAL_RECORDS=1을 주거나, 내 PC의 .streamlit/secrets.toml 맨 위에
    local_records = true 를 넣으면 [connections.records]가 있어도 로컬 SQLite를 씁니다. 배포 앱에는 넣지 않습니다.
    """
    if getenv("ROLL_WATCH_LOCAL_RECORDS", "").strip().lower() in ("1", "true", "yes"):
        return True
    try:
        return st.secrets.get("local_records") is True
    except (StreamlitSecretNotFoundError, TypeError, ValueError, AttributeError):
        return False


def open_study(path, session_key=None, *, seed_path=None):
    try:
        external = "records" in st.secrets.get("connections", {}) and not local_records_forced()
    except StreamlitSecretNotFoundError as exc:
        if exc.__cause__:
            logger.error("Secrets 파일을 읽지 못했습니다 · %s", type(exc.__cause__).__name__)
            raise RecordsError("Secrets의 기록 DB 설정을 확인해 주세요.") from None
        external = False
    except (TypeError, ValueError, AttributeError) as exc:
        logger.error("Secrets의 connections 설정 형식이 올바르지 않습니다 · %s", type(exc).__name__)
        raise RecordsError("Secrets의 기록 DB 설정을 확인해 주세요.") from None

    try:
        if external:
            connection = st.connection(
                "records", type="sql", pool_pre_ping=True, pool_recycle=280, hide_parameters=True,
            )
            return StudyRecords(lambda: connection.session, session_key, "외부 PostgreSQL")
        engine = local_engine(path, seed_path, schema=LOCAL_SCHEMA.read_text(encoding="utf-8"))
        return StudyRecords(lambda: Session(engine), session_key, "로컬 SQLite")
    except (SQLAlchemyError, sqlite3.Error, OSError, ImportError, TypeError, ValueError) as exc:
        logger.error("기록 DB에 연결하지 못했습니다 (%s) · %s",
                     "외부 PostgreSQL" if external else "로컬 SQLite", describe_db_error(exc))
        raise RecordsError("학습 기록 DB 설정을 확인해 주세요.") from None


class StudyRecords:
    def __init__(self, session_factory, session_key, backend_label):
        self.session_factory = session_factory
        self.session_key = session_key
        self.backend_label = backend_label
        # 외부 DB는 한 번 오갈 때 1초 안팎이 걸립니다. 한 화면을 그리는 동안 같은 조회를 여러 번 하지 않도록
        # 읽은 값을 이 객체(화면 한 번 그릴 때마다 새로 만듦)에 보관하고, 무엇이든 저장하면 비웁니다.
        self._reads = {}

    def for_session(self, session_key):
        return StudyRecords(self.session_factory, session_key, self.backend_label)

    def _read_once(self, name, load):
        if name not in self._reads:
            with self._transaction(write=False) as session:
                self._reads[name] = load(session)
        return self._reads[name]

    @contextmanager
    def _transaction(self, write=True):
        if write:
            self._reads.clear()
        try:
            with self.session_factory() as session, session.begin():
                yield session
        except SQLAlchemyError as exc:
            # 원래 오류는 RecordsError에서 지우므로(SQL 값이 화면·로그에 나가지 않게) 원인을 여기서 남깁니다.
            logger.error("기록 DB 처리 실패 (%s) · %s", self.backend_label, describe_db_error(exc))
            raise RecordsError("학습 기록 DB를 읽거나 저장하지 못했습니다.") from None

    def issue_session(self, alias="ROLL WATCH 학습자", group_name=None):
        key = uuid4().hex
        issued = self.for_session(key)
        with self._transaction() as session:
            session.execute(text(
                "INSERT INTO learning_session(session_key, alias) VALUES (:key, :alias)"
            ), {"key": key, "alias": alias})
            session.execute(text(
                "INSERT INTO learning_resume(session_key, state_json, revision) VALUES (:key, '{}', 1)"
            ), {"key": key})
            issued._record_activity(session, group_name)
            # 발급한 코드를 기억해 두면 바로 이어지는 access_code()가 DB를 다시 찾지 않습니다.
            issued._reads["access_code"] = issued._assign_access_code(session)
        return issued

    def for_access_code(self, code):
        stored_code = ACCESS_CODE_PREFIX + code if ACCESS_CODE_PATTERN.fullmatch(code) else code
        with self._transaction() as session:
            key = session.execute(text(
                "SELECT session_key FROM learning_access_code WHERE access_code = :code"
            ), {"code": stored_code}).scalar()
        return self.for_session(key) if key else None

    def _assign_access_code(self, session):
        lookup = text("SELECT access_code FROM learning_access_code WHERE session_key = :key")
        existing = session.execute(lookup, {"key": self.session_key}).scalar()
        if existing:
            return existing.removeprefix(ACCESS_CODE_PREFIX)
        for _ in range(8):
            code = choice(ascii_uppercase) + "".join(choice(digits) for _ in range(6))
            assigned = session.execute(text(
                """INSERT INTO learning_access_code(access_code, session_key) VALUES (:code, :key)
                   ON CONFLICT DO NOTHING RETURNING access_code"""
            ), {"code": ACCESS_CODE_PREFIX + code, "key": self.session_key}).scalar()
            if assigned:
                return code
            existing = session.execute(lookup, {"key": self.session_key}).scalar()
            if existing:
                return existing.removeprefix(ACCESS_CODE_PREFIX)
        raise RecordsError("빈 학습 코드를 찾지 못했습니다. 다시 발급해 주세요.")

    def access_code(self):
        if "access_code" not in self._reads:
            with self._transaction() as session:
                code = self._assign_access_code(session)
            self._reads["access_code"] = code
        return self._reads["access_code"]

    def load_progress(self):
        with self._transaction() as session:
            row = session.execute(text(
                """SELECT p.state_json, p.revision FROM learning_session s
                   LEFT JOIN learning_resume p USING (session_key)
                   WHERE s.session_key = :key"""
            ), {"key": self.session_key}).first()
            return (row[0] or "{}", row[1] or 0) if row is not None else None

    def save_progress(self, state_json, revision):
        with self._transaction() as session:
            parameters = {"key": self.session_key, "state": state_json, "revision": revision}
            if revision == 0:
                statement = """INSERT INTO learning_resume(session_key, state_json, revision)
                               VALUES (:key, :state, 1) ON CONFLICT(session_key) DO NOTHING
                               RETURNING revision"""
            else:
                statement = """UPDATE learning_resume SET state_json = :state, revision = revision + 1
                               WHERE session_key = :key AND revision = :revision
                               RETURNING revision"""
            saved_revision = session.execute(text(statement), parameters).scalar()
            if saved_revision is not None:
                self._record_activity(session)
            return saved_revision

    def _record_activity(self, session, group_name=None):
        last_activity = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S")
        session.execute(text(
            """INSERT INTO learning_activity(session_key, group_name, last_activity_at)
               VALUES (:key, :group_name, :last_activity)
               ON CONFLICT(session_key) DO UPDATE SET last_activity_at = excluded.last_activity_at"""
        ), {"key": self.session_key, "group_name": group_name, "last_activity": last_activity})

    def report_reviews(self):
        with self._transaction() as session:
            rows = session.execute(text(
                """SELECT case_id, submission_id, feedback FROM learning_report_review
                   WHERE session_key = :key"""
            ), {"key": self.session_key}).all()
        return {(case_id, submission): feedback for case_id, submission, feedback in rows}

    def training_roster(self, groups):
        parameters = _training_scope_params(groups)
        with self._transaction() as session:
            learners = session.execute(text(f"""
                SELECT learner.session_key, learner.alias, code.access_code,
                       learner.started_at, activity.last_activity_at, resume.state_json, resume.revision,
                       (SELECT MAX(entered_at) FROM case_progress p WHERE p.session_key = learner.session_key) AS last_visit,
                       (SELECT COUNT(*) FROM judgment_submission j WHERE j.session_key = learner.session_key) AS judgments,
                       (SELECT COUNT(*) FROM quiz_answer q WHERE q.session_key = learner.session_key) AS quiz_answers
                FROM learning_session learner
                LEFT JOIN learning_activity activity USING (session_key)
                LEFT JOIN learning_resume resume USING (session_key)
                LEFT JOIN learning_access_code code USING (session_key)
                WHERE {TRAINING_SCOPE}
            """).bindparams(TRAINING_GROUPS_PARAM), parameters).mappings().all()
            assessments = session.execute(text(f"""
                SELECT session_key, form, result_json FROM roll_watch_assessment
                WHERE session_key IN ({TRAINING_SESSION_IDS})
            """).bindparams(TRAINING_GROUPS_PARAM), parameters).all()
            reports = session.execute(text(f"""
                SELECT session_key, case_id, submission_id, feedback FROM learning_report_review
                WHERE session_key IN ({TRAINING_SESSION_IDS})
            """).bindparams(TRAINING_GROUPS_PARAM), parameters).all()
        roster = {row["session_key"]: {**row, "progress": json.loads(row["state_json"] or "{}"),
                                     "assessments": {}, "report_reviews": {}} for row in learners}
        for key, form, result in assessments:
            if key in roster:
                roster[key]["assessments"][form] = (json.loads(result), result)
        for key, case_id, submission, feedback in reports:
            if key in roster:
                roster[key]["report_reviews"][case_id, submission] = feedback
        return roster

    def training_quiz_answers(self, groups):
        """담당 범위 학습자의 사전·사후·사례 응답. (학습자, 문항, 정답 여부) 목록입니다."""
        with self._transaction() as session:
            return session.execute(text(f"""
                SELECT session_key, quiz_id, is_correct FROM quiz_answer
                WHERE quiz_kind IN ('사전', '사후', '사례') AND session_key IN ({TRAINING_SESSION_IDS})
            """).bindparams(TRAINING_GROUPS_PARAM), _training_scope_params(groups)).all()

    def save_assessment_review(self, groups, learner_key, form, original, graded):
        with self._transaction() as session:
            return session.execute(text(f"""
                UPDATE roll_watch_assessment SET result_json = :graded
                WHERE session_key = :key AND form = :form AND result_json = :original
                      AND session_key IN ({TRAINING_SESSION_IDS})
                RETURNING form
            """).bindparams(TRAINING_GROUPS_PARAM), {
                **_training_scope_params(groups), "key": learner_key, "form": form, "original": original,
                "graded": json.dumps(graded, ensure_ascii=False),
            }).scalar() is not None

    def save_report_review(self, groups, learner_key, case_id, submission, revision, feedback):
        with self._transaction() as session:
            return session.execute(text(f"""
                INSERT INTO learning_report_review(session_key, case_id, submission_id, feedback)
                SELECT session_key, :case_id, :submission, :feedback FROM learning_resume
                WHERE session_key = :key AND revision = :revision AND session_key IN ({TRAINING_SESSION_IDS})
                ON CONFLICT DO NOTHING RETURNING case_id
            """).bindparams(TRAINING_GROUPS_PARAM), {
                **_training_scope_params(groups), "key": learner_key, "case_id": case_id,
                "submission": submission, "revision": revision, "feedback": feedback,
            }).scalar() is not None

    def assessments(self):
        with self._transaction() as session:
            rows = session.execute(text(
                "SELECT form, result_json FROM roll_watch_assessment WHERE session_key = :key ORDER BY form"
            ), {"key": self.session_key}).all()
        return {form: json.loads(result) for form, result in rows}

    def _start(self, session):
        session.execute(text(
            """INSERT INTO learning_session(session_key, alias)
               VALUES (:key, 'ROLL WATCH 학습자') ON CONFLICT(session_key) DO NOTHING"""
        ), {"key": self.session_key})

    def _visit(self, session, case_id, screens):
        if screens:
            session.execute(text(
                """INSERT INTO case_progress(session_key, case_id, screen)
                   VALUES (:key, :case_id, :screen)
                   ON CONFLICT(session_key, case_id, screen) DO NOTHING"""
            ), [{"key": self.session_key, "case_id": case_id, "screen": screen} for screen in screens])

    def visit(self, case_id, *screens):
        with self._transaction() as session:
            self._start(session)
            self._visit(session, case_id, screens)

    def save_judgment(self, case_id, judged_anomaly, judged_type=None):
        with self._transaction() as session:
            self._start(session)
            session.execute(text(
                """INSERT INTO judgment_submission(session_key, case_id, judged_anomaly, judged_type)
                   VALUES (:key, :case_id, :anomaly, :kind)
                   ON CONFLICT(session_key, case_id) DO NOTHING"""
            ), {"key": self.session_key, "case_id": case_id, "anomaly": int(judged_anomaly), "kind": judged_type})
            self._visit(session, case_id, ("C",))

    def prefetch(self, *names):
        """여러 조회를 DB 한 번 왕복으로 미리 읽어 둡니다. 예: prefetch("quiz", "history", "profile")."""
        queries = {
            "profile": ("SELECT alias, learner_group FROM learning_session WHERE session_key = :key", "first"),
            "judged": ("SELECT case_id FROM judgment_submission WHERE session_key = :key", "set"),
            "history": ("SELECT case_id, screen FROM case_progress WHERE session_key = :key ORDER BY case_id, screen", "all"),
            "quiz": ("SELECT quiz_id, is_correct FROM quiz_answer WHERE session_key = :key", "all"),
            "counts": ("""SELECT (SELECT COUNT(*) FROM judgment_submission WHERE session_key = :key),
                                (SELECT COUNT(*) FROM roll_watch_assessment WHERE session_key = :key)""", "one"),
        }
        missing = [name for name in names if name not in self._reads]
        if not missing:
            return
        with self._transaction(write=False) as session:
            for name in missing:
                sql, shape = queries[name]
                result = session.execute(text(sql), {"key": self.session_key})
                self._reads[name] = {"first": result.first, "all": result.all, "one": result.one,
                                     "set": lambda: frozenset(result.scalars())}[shape]()

    def judged_case_ids(self):
        """예비 판단을 저장한 코일 전체. 판단 연습 4건을 한 번에 확인하려고 한 번만 읽습니다."""
        return self._read_once("judged", lambda session: frozenset(session.execute(text(
            "SELECT case_id FROM judgment_submission WHERE session_key = :key"
        ), {"key": self.session_key}).scalars()))

    def has_judgment(self, case_id):
        return case_id in self.judged_case_ids()

    def profile(self):
        return self._read_once("profile", lambda session: session.execute(text(
            "SELECT alias, learner_group FROM learning_session WHERE session_key = :key"
        ), {"key": self.session_key}).first())

    def start_case(self, alias, group, case_id):
        with self._transaction() as session:
            session.execute(text(
                """INSERT INTO learning_session(session_key, alias, learner_group)
                   VALUES (:key, :alias, COALESCE(:group_name, '미지정'))
                   ON CONFLICT(session_key) DO UPDATE
                   SET alias = excluded.alias,
                       learner_group = COALESCE(:group_name, learning_session.learner_group)"""
            ), {"key": self.session_key, "alias": alias, "group_name": group})
            self._visit(session, case_id, ("A",))

    def journey_history(self):
        return list(self._read_once("history", lambda session: session.execute(text(
            "SELECT case_id, screen FROM case_progress WHERE session_key = :key ORDER BY case_id, screen"
        ), {"key": self.session_key}).all()))

    def quiz_answers(self):
        return dict(self._read_once("quiz", lambda session: session.execute(text(
            "SELECT quiz_id, is_correct FROM quiz_answer WHERE session_key = :key"
        ), {"key": self.session_key}).all()))

    def course_quiz_responses(self):
        with self._transaction() as session:
            rows = session.execute(text(
                """SELECT quiz_id, chosen_index, is_correct, answered_at FROM quiz_answer
                   WHERE session_key = :key AND quiz_kind IN ('사전', '사후')"""
            ), {"key": self.session_key})
            return {row.quiz_id: row for row in rows}

    def save_quiz(self, items, chosen):
        rows = [
            {"key": self.session_key, "quiz_id": item["quiz_id"], "kind": item["quiz_kind"],
             "chosen": option, "correct": int(option == item["answer_index"])}
            for item, option in zip(items, chosen, strict=True)
        ]
        if not rows:
            return
        with self._transaction() as session:
            self._start(session)
            session.execute(text(
                """INSERT INTO quiz_answer(session_key, quiz_id, quiz_kind, chosen_index, is_correct)
                   VALUES (:key, :quiz_id, :kind, :chosen, :correct)
                   ON CONFLICT(session_key, quiz_id) DO NOTHING"""
            ), rows)
            for case_id in {item["case_id"] for item in items if item["case_id"]}:
                self._visit(session, case_id, ("E",))

    def save_assessment(self, form, attempt):
        with self._transaction() as session:
            self._start(session)
            saved = session.execute(text(
                """INSERT INTO roll_watch_assessment(session_key, form, result_json)
                   VALUES (:key, :form, :result)
                   ON CONFLICT(session_key, form) DO NOTHING RETURNING form"""
            ), {"key": self.session_key, "form": form, "result": json.dumps(attempt, ensure_ascii=False)}).scalar()
            if saved is None:
                raise RecordsError("이미 제출된 평가입니다. 저장된 기록을 다시 불러와 주세요.")

    def saved_counts(self):
        return self._read_once("counts", lambda session: session.execute(text(
            """SELECT (SELECT COUNT(*) FROM judgment_submission WHERE session_key = :key),
                      (SELECT COUNT(*) FROM roll_watch_assessment WHERE session_key = :key)"""
        ), {"key": self.session_key}).one())

    def export_csv(self):
        with self._transaction() as session:
            result = session.execute(text(
                """SELECT entered_at AS recorded_at, '화면' AS kind, case_id, screen AS item,
                          CAST(NULL AS INTEGER) AS answer, CAST(NULL AS INTEGER) AS correct, NULL AS fault
                   FROM case_progress WHERE session_key = :key
                   UNION ALL
                   SELECT submitted_at, '예비 판단', case_id, NULL, judged_anomaly, NULL, judged_type
                   FROM judgment_submission WHERE session_key = :key
                   UNION ALL
                   SELECT answered_at, quiz_kind, NULL, CAST(quiz_id AS TEXT), chosen_index, is_correct, NULL
                   FROM quiz_answer WHERE session_key = :key
                   ORDER BY recorded_at, kind, case_id, item"""
            ), {"key": self.session_key})
            output = StringIO(newline="")
            writer = csv.writer(output)
            writer.writerow(("기록 시각", "종류", "사례 ID", "화면 또는 문항", "응답", "정답 여부", "이상 유형"))
            writer.writerows(result)
            return output.getvalue().encode("utf-8-sig")
