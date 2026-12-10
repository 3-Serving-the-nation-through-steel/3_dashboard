"""테스트 공통 설정.

- 앱 폴더를 import 경로에 넣습니다.
- 3D·공정 그림 같은 사용자 정의 컴포넌트는 테스트 도구(AppTest)에서 렌더링되지 않아 빈 함수로 바꿉니다.
- 기록 DB는 임시 SQLite 파일을 쓰고, Secrets는 테스트용 값만 넣어 실제 secrets.toml(외부 DB)을 읽지 않습니다.
"""
from pathlib import Path
import sys

import pytest

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))


@pytest.fixture
def make_app(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    import process_lab
    import screens_cases
    import screens_learning

    monkeypatch.setattr(screens_learning, "show_normal_mill_viewer", lambda case: 2)
    monkeypatch.setattr(screens_learning, "show_journey_diagram", lambda case: None)
    monkeypatch.setattr(screens_cases, "show_mill_viewer", lambda *args, **kwargs: None)
    monkeypatch.setattr(process_lab, "show_process_lab", lambda case: None)
    monkeypatch.setenv("ROLL_WATCH_RECORDS_DB", str(tmp_path / "learning_records.db"))
    monkeypatch.delenv("ROLL_WATCH_REQUIRE_LOGIN", raising=False)

    def factory(*, sqlite=True):
        monkeypatch.setenv("ROLL_WATCH_USE_SQLITE", "1" if sqlite else "0")
        app = AppTest.from_file(str(APP_DIR / "app.py"), default_timeout=120)
        # 비어 있지 않은 secrets를 넣어야 AppTest가 .streamlit/secrets.toml을 읽지 않습니다.
        app.secrets["tests"] = {"isolated": True}
        return app

    return factory


def start_new_learner(app):
    """신규 학습자로 코드를 발급받고 첫 학습 화면까지 들어갑니다."""
    app.run()
    next(w for w in app.text_input if w.label == "닉네임").input("테스트")
    next(b for b in app.button if b.label == "학습 코드 발급").click()
    app.run()
    next(b for b in app.button if b.label == "학습 시작").click()
    app.run()
    return app
