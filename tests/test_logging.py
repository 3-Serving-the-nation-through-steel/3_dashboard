"""DB 오류가 로그에 남는지, 그리고 로그에 비밀번호·SQL 값이 나가지 않는지 확인합니다."""
import logging
import sqlite3

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, OperationalError

from app_logging import ROOT_LOGGER, describe_db_error
from records_db import RecordsError, StudyRecords


@pytest.fixture
def logs(caplog):
    # 앱 로거는 Streamlit 로그와 섞이지 않게 상위로 전달하지 않으므로 caplog 핸들러를 직접 붙입니다.
    logger = logging.getLogger(ROOT_LOGGER)
    logger.addHandler(caplog.handler)
    yield caplog
    logger.removeHandler(caplog.handler)


def integrity_error(secret_value):
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE t (code TEXT UNIQUE)"))
        connection.execute(text("INSERT INTO t VALUES (:code)"), {"code": secret_value})
        with pytest.raises(IntegrityError) as raised:
            connection.execute(text("INSERT INTO t VALUES (:code)"), {"code": secret_value})
    return raised.value


def test_describe_db_error_excludes_sql_and_values():
    summary = describe_db_error(integrity_error("V7823490"))
    assert "IntegrityError" in summary and "UNIQUE constraint failed" in summary
    assert "V7823490" not in summary and "INSERT" not in summary


def test_describe_db_error_hides_connection_password():
    error = OperationalError("SELECT 1", {}, Exception(
        'connection to "postgresql://learner:s3cr3t@db.example/neondb" failed: password=s3cr3t rejected'))
    summary = describe_db_error(error)
    assert "s3cr3t" not in summary
    assert "learner:***@" in summary and "password=***" in summary


def test_failed_transaction_is_logged_with_cause(logs):
    def broken_session():
        raise OperationalError("SELECT 1", {}, sqlite3.OperationalError("database is locked"))

    records = StudyRecords(broken_session, "0" * 32, "로컬 SQLite")
    with pytest.raises(RecordsError):
        records.assessments()
    messages = [record.getMessage() for record in logs.records]
    assert any("기록 DB 처리 실패" in m and "database is locked" in m for m in messages)
    assert all("0" * 32 not in m for m in messages)  # 세션 키는 남기지 않습니다.


def test_screen_handler_logs_with_traceback(logs):
    from study_session import refresh_assessments

    class FailingRecords:
        def assessments(self):
            raise RecordsError("학습 기록 DB를 읽거나 저장하지 못했습니다.")

    refresh_assessments(FailingRecords())
    record = next(r for r in logs.records if r.name == f"{ROOT_LOGGER}.study_session")
    assert record.levelno == logging.ERROR and record.exc_info is not None
    assert "교육 담당자 평가 조회 실패" in record.getMessage()

