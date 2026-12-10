"""앱을 실제로 실행해 화면별 오류가 없는지 확인합니다. 실행: python -m pytest"""
import pytest

from conftest import start_new_learner
from course import MENU_PREVIEW, MENU_RESULTS, build_menus

ALL_MENUS = build_menus(has_pre_quiz=True, has_journey=True)


def unlock_all(app):
    state = app.session_state
    state["dashboard_checkpoints"] = {"preview": True, "normal": True, "glossary": True}
    state["analysis_evidence"] = {"test": (1, "force", "메모", "확인")}
    state["practice_judgments"] = {"test": "판단"}
    state["db_course_complete"] = True


def errors(app):
    return [exception.message for exception in app.exception]


def test_start_screen(make_app):
    app = make_app()
    app.run()
    assert not errors(app)
    assert any(title.value == "ROLL WATCH" for title in app.title)


def test_new_learner_starts_at_first_step(make_app):
    app = start_new_learner(make_app())
    assert not errors(app)
    progress = [element.proto.text for element in app.sidebar.get("progress")]
    assert progress and progress[0].startswith("진행 1/")
    assert app.session_state["learn_page"] == MENU_PREVIEW
    locked = [button.label for button in app.sidebar.button if button.disabled]
    assert MENU_RESULTS in locked
    # 테스트는 외부 PostgreSQL이 아니라 임시 SQLite 기록 DB에 저장해야 합니다.
    assert any(caption.value == "학습 기록 저장 · 로컬 SQLite" for caption in app.sidebar.caption)


@pytest.mark.parametrize("menu", ALL_MENUS)
def test_each_screen_renders(make_app, menu):
    app = start_new_learner(make_app())
    unlock_all(app)
    app.session_state["learn_page"] = menu
    app.run()
    assert not errors(app), menu
    assert app.session_state["learn_page"] == menu


@pytest.mark.parametrize("menu", ["정상 공정 이해", "이상 사례 분석", "학습 결과"])
def test_example_data_mode(make_app, menu):
    """service.db 없이 예제 데이터(sample_data/cases.json)로 실행하는 모드."""
    app = start_new_learner(make_app(sqlite=False))
    unlock_all(app)
    app.session_state["learn_page"] = menu
    app.run()
    assert not errors(app), menu
    assert any("TCM Dataset 3" in caption.value for caption in app.caption)
