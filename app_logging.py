"""ROLL WATCH 로그 설정.

로그는 표준 출력(stderr)으로 나가므로 로컬에서는 터미널, Streamlit Cloud에서는 Manage app의 로그에서 봅니다.
레벨은 환경변수 ROLL_WATCH_LOG_LEVEL(기본 INFO)로 바꿉니다.

로그에는 학습 코드, 세션 키, 닉네임, 답안 같은 학습자 정보와 SQL 값을 남기지 않습니다.
사례 ID(D3-…)처럼 합성 데이터의 식별자와 오류 종류만 남깁니다.
"""
import logging
import os
import re

ROOT_LOGGER = "roll_watch"
_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
# 연결 주소의 비밀번호(postgresql://user:비밀번호@host)와 password=값 형태를 가립니다.
_SECRET = re.compile(r"(?P<head>://[^:/@\s]+:)[^@\s]+@|(?P<key>password\s*=\s*)\S+", re.IGNORECASE)


def get_logger(name):
    root = logging.getLogger(ROOT_LOGGER)
    # Streamlit은 실행할 때마다 스크립트를 다시 돌리므로 핸들러가 중복되지 않게 한 번만 붙입니다.
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_FORMAT))
        root.addHandler(handler)
        root.setLevel(os.getenv("ROLL_WATCH_LOG_LEVEL", "INFO").upper())
        root.propagate = False
    return logging.getLogger(f"{ROOT_LOGGER}.{name}")


def _hide_secrets(text):
    return _SECRET.sub(lambda m: f"{m['head']}***@" if m["head"] else f"{m['key']}***", text)


def describe_db_error(exc):
    """DB 오류를 로그 한 줄로 요약합니다.

    SQLAlchemy 오류 문자열에는 SQL 문과 값이 들어가므로 쓰지 않고, 원래 드라이버 오류의
    종류, 오류 코드, 메시지 첫 줄만 씁니다. PostgreSQL의 DETAIL 줄(중복된 값 등)은 첫 줄 뒤에 있어 빠집니다.
    """
    original = getattr(exc, "orig", None) or exc
    parts = [type(exc).__name__]
    if original is not exc:
        parts.append(type(original).__name__)
    code = getattr(original, "pgcode", None) or getattr(original, "sqlite_errorname", None)
    if code:
        parts.append(f"code={code}")
    message = str(original).strip().splitlines()
    if message:
        parts.append(_hide_secrets(message[0])[:200])
    return " · ".join(parts)
