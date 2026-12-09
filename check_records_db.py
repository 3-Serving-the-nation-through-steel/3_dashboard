"""Verify the app's records operations against a configured test database."""
import argparse
from pathlib import Path
import sqlite3
import tomllib
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from records_db import ACCESS_CODE_PATTERN, RecordsError, StudyRecords, local_engine


def check(engine):
    key = f"TEST-{uuid4().hex}"
    coil = "D3-17163"
    session_factory = lambda: Session(engine)
    records = StudyRecords(session_factory, key, engine.dialect.name)
    try:
        records.start_case("[시험] 연결 확인", "우리 팀", coil)
        records.visit(coil, "B", "B")
        records.save_judgment(coil, True, "Electric")
        records.visit(coil, "D")
        item = {"quiz_id": 1, "quiz_kind": "사례", "case_id": coil, "answer_index": 0}
        records.save_quiz([item], [0])
        records.save_quiz([item], [1])
        records.save_assessment("A", {"test": True})
        resumed = records.for_session(key)
        code = resumed.access_code()
        state_json = '{"learn_page":"학습 평가"}'
        revision = resumed.save_progress(state_json, 0)
        if (not resumed.has_judgment(coil)
            or resumed.profile()[0] != "[시험] 연결 확인"
            or resumed.quiz_answers() != {1: 1}
            or [tuple(row) for row in resumed.journey_history()] != [(coil, step) for step in "ABCDE"]
            or tuple(resumed.saved_counts()) != (1, 1)
            or not ACCESS_CODE_PATTERN.fullmatch(code)
            or resumed.for_access_code(code).session_key != key
            or resumed.load_progress() != (state_json, revision)
            or resumed.save_progress("{}", 0) is not None
            or coil not in resumed.export_csv().decode("utf-8-sig")):
            raise RecordsError("기록 읽기, 중복 제출 또는 CSV 결과가 예상과 다릅니다.")
    finally:
        with engine.begin() as database:
            parameters = {"key": key}
            database.execute(text("DELETE FROM roll_watch_assessment WHERE session_key = :key"), parameters)
            database.execute(text("DELETE FROM learning_session WHERE session_key = :key"), parameters)
            remaining = database.execute(text(
                """SELECT (SELECT COUNT(*) FROM case_progress WHERE session_key = :key)
                         + (SELECT COUNT(*) FROM judgment_submission WHERE session_key = :key)
                         + (SELECT COUNT(*) FROM quiz_answer WHERE session_key = :key)"""
            ), parameters).scalar_one()
        if remaining:
            raise RecordsError("삭제 후 연결된 시험 기록이 남아 있습니다.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", type=Path, help="로컬 시험용 SQLite 파일")
    parser.add_argument("--secrets", type=Path, default=Path(".streamlit/secrets.toml"))
    args = parser.parse_args()
    try:
        if args.sqlite:
            engine = local_engine(args.sqlite)
        else:
            with args.secrets.open("rb") as secrets:
                url = tomllib.load(secrets)["connections"]["records"]["url"]
            engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
        check(engine)
    except (OSError, KeyError, ValueError, TypeError, ImportError, sqlite3.Error, SQLAlchemyError, RecordsError):
        parser.exit(1, "실패. 접속 설정과 학습 기록 스키마를 확인해 주세요.\n")
    finally:
        if "engine" in locals():
            engine.dispose()

    print("통과. A~E 기록 저장, 학습 위치 복원, 중복 처리, CSV 내보내기, 시험 행 삭제를 확인했습니다.")


if __name__ == "__main__":
    main()
