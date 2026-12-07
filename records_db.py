"""ROLL WATCH records stored in PostgreSQL or in the local SQLite database."""
from contextlib import closing, contextmanager
import csv
from io import StringIO
import json
from pathlib import Path
import sqlite3

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError


class RecordsError(RuntimeError):
    """A records operation failed. The message is safe to display in the app."""


@st.cache_resource
def local_engine(path):
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    schema = Path(__file__).with_name("schema_local.sql").read_text(encoding="utf-8")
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


def open_study(path, session_key):
    try:
        external = "records" in st.secrets.get("connections", {})
    except StreamlitSecretNotFoundError as exc:
        if exc.__cause__:
            raise RecordsError("Secrets의 기록 DB 설정을 확인해 주세요.") from None
        external = False
    except (TypeError, ValueError, AttributeError):
        raise RecordsError("Secrets의 기록 DB 설정을 확인해 주세요.") from None

    try:
        if external:
            connection = st.connection(
                "records", type="sql", pool_pre_ping=True, pool_recycle=280, hide_parameters=True,
            )
            return StudyRecords(lambda: connection.session, session_key, "외부 PostgreSQL")
        engine = local_engine(path)
        return StudyRecords(lambda: Session(engine), session_key, "로컬 SQLite")
    except (SQLAlchemyError, sqlite3.Error, OSError, ImportError, TypeError, ValueError):
        raise RecordsError("학습 기록 DB 설정을 확인해 주세요.") from None


class StudyRecords:
    def __init__(self, session_factory, session_key, backend_label):
        self.session_factory = session_factory
        self.session_key = session_key
        self.backend_label = backend_label

    def for_session(self, session_key):
        return StudyRecords(self.session_factory, session_key, self.backend_label)

    @contextmanager
    def _transaction(self):
        try:
            with self.session_factory() as session, session.begin():
                yield session
        except SQLAlchemyError:
            raise RecordsError("학습 기록 DB를 읽거나 저장하지 못했습니다.") from None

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

    def has_judgment(self, case_id):
        with self._transaction() as session:
            return session.execute(text(
                "SELECT 1 FROM judgment_submission WHERE session_key = :key AND case_id = :case_id"
            ), {"key": self.session_key, "case_id": case_id}).scalar() is not None

    def profile(self):
        with self._transaction() as session:
            return session.execute(text(
                "SELECT alias, learner_group FROM learning_session WHERE session_key = :key"
            ), {"key": self.session_key}).first()

    def start_case(self, alias, group, case_id):
        with self._transaction() as session:
            session.execute(text(
                """INSERT INTO learning_session(session_key, alias, learner_group) VALUES (:key, :alias, :group_name)
                   ON CONFLICT(session_key) DO UPDATE SET alias = excluded.alias, learner_group = excluded.learner_group"""
            ), {"key": self.session_key, "alias": alias, "group_name": group})
            self._visit(session, case_id, ("A",))

    def journey_history(self):
        with self._transaction() as session:
            return session.execute(text(
                "SELECT case_id, screen FROM case_progress WHERE session_key = :key ORDER BY case_id, screen"
            ), {"key": self.session_key}).all()

    def quiz_answers(self):
        with self._transaction() as session:
            rows = session.execute(text(
                "SELECT quiz_id, is_correct FROM quiz_answer WHERE session_key = :key"
            ), {"key": self.session_key})
            return dict(rows.all())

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
            session.execute(text(
                """INSERT INTO roll_watch_assessment(session_key, form, result_json)
                   VALUES (:key, :form, :result)
                   ON CONFLICT(session_key, form) DO UPDATE SET result_json = excluded.result_json"""
            ), {"key": self.session_key, "form": form, "result": json.dumps(attempt, ensure_ascii=False)})

    def saved_counts(self):
        with self._transaction() as session:
            return session.execute(text(
                """SELECT (SELECT COUNT(*) FROM judgment_submission WHERE session_key = :key),
                          (SELECT COUNT(*) FROM roll_watch_assessment WHERE session_key = :key)"""
            ), {"key": self.session_key}).one()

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
