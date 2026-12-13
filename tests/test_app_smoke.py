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


def test_new_learner_starts_at_first_step(make_app, tmp_path):
    app = start_new_learner(make_app())
    assert not errors(app)
    progress = [element.proto.text for element in app.sidebar.get("progress")]
    assert progress and progress[0].startswith("진행 1/")
    assert app.session_state["learn_page"] == MENU_PREVIEW
    locked = [button.label for button in app.sidebar.button if button.disabled]
    assert MENU_RESULTS in locked
    # 테스트는 외부 PostgreSQL이 아니라 임시 SQLite 기록 DB에 저장해야 합니다.
    assert (tmp_path / "learning_records.db").exists()
    # 저장소 종류 같은 개발용 말은 학습자 화면에 보이지 않습니다.
    assert not any("SQLite" in c.value or "PostgreSQL" in c.value for c in app.sidebar.caption)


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


PRACTICE_CASES = ["D6-14233", "D6-14680", "D6-07943", "D6-03000"]


@pytest.mark.parametrize("case_id", PRACTICE_CASES)
def test_practice_case_starts_like_other_cases(make_app, case_id):
    """BUG-05: 판단 연습 사례도 정답 변수가 아니라 S1 압하율에서 시작합니다."""
    app = start_new_learner(make_app())
    unlock_all(app)
    app.session_state["learn_page"] = "A~E 코일 학습"
    app.session_state["journey_case_id"] = case_id
    app.session_state["journey_step"] = 1
    app.run()
    assert not errors(app), case_id
    headings = [block.value for block in app.markdown]
    assert "#### 다섯 스탠드의 압하율" in headings, case_id
    assert any(text.startswith("**S1 관측값") for text in headings), case_id

    app.session_state["journey_step"] = 2
    app.run()
    assert not errors(app), case_id
    stand = next(box for box in app.selectbox if box.label == "비교할 스탠드")
    variable = next(box for box in app.selectbox if box.label == "비교할 수치")
    assert (stand.value, variable.value) == (1, "reduction"), case_id


def test_trainer_sees_education_effect(make_app, tmp_path, monkeypatch):
    """교육 담당자 '교육 효과' 화면: 사전 3/10 → 사후 8/10 학습자 한 명이면 평균 +5, 수료율 100%."""
    from db_bridge import BASE, course_quiz_items
    from records_db import open_study
    from trainer_access import _code_digest

    app = make_app()
    code = "TESTLEAD1234ABCD"
    app.secrets["training_staff"] = {"lead": {"code": code, "all_learners": True}}
    # 테스트 밖에서 open_study를 부르면 실제 secrets.toml(팀 외부 DB)을 읽으므로 비워 둡니다.
    import records_db
    monkeypatch.setattr(records_db.st, "secrets", {})
    store = open_study(tmp_path / "learning_records.db", seed_path=BASE / "local.db")
    assert store.backend_label == "로컬 SQLite"
    learner = store.issue_session("효과시험")
    items = course_quiz_items(BASE / "service.db")
    for kind, right in (("사전", 3), ("사후", 8)):
        chosen = [item for item in items if item["quiz_kind"] == kind]
        answers = [item["answer_index"] if n < right else (item["answer_index"] + 1) % len(item["options"])
                   for n, item in enumerate(chosen)]
        learner.save_quiz(chosen, answers)
    app.session_state["training_login"] = ("lead", _code_digest(code))
    app.session_state["trainer_menu"] = "교육 효과"
    app.run()
    assert not errors(app)
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["사전·사후 모두 제출"] == "1명"
    assert metrics["사전 평균"] == "3.0/10" and metrics["사후 평균"] == "8.0/10"
    assert metrics["수료율"] == "100%"
