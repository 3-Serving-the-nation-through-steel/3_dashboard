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
    # UAT 4차: 잠긴 메뉴에는 자물쇠 표시가 붙습니다.
    assert f"🔒 {MENU_RESULTS}" in locked
    # 테스트는 외부 PostgreSQL이 아니라 임시 SQLite 기록 DB에 저장해야 합니다.
    assert (tmp_path / "learning_records.db").exists()
    # 저장소 종류 같은 개발용 말은 학습자 화면에 보이지 않습니다.
    assert not any("SQLite" in c.value or "PostgreSQL" in c.value for c in app.sidebar.caption)


@pytest.mark.parametrize("menu", ALL_MENUS)
def test_each_screen_renders(make_app, menu, monkeypatch):
    import course
    # 평가 3단계(사후, 사례, 종합 평가)를 실제로 다 풀지 않고 학습 결과 화면을 엽니다.
    monkeypatch.setattr(course.Course, "assessment_finished", lambda self: True)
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
    for kind, right in (("사전", 3), ("사후", 8)):  # 사례 문항과 종합 평가는 아직 안 함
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
    # 평가 3단계를 다 마치지 않았으므로 아직 수료율에 들어가지 않습니다.
    assert metrics["수료율"] == "—"

    # 12/14 피드백: 담당자 화면이 사례 문항을 빼고 세서, 사례 문항을 안 풀어도 수료로 보였습니다.
    cases = [item for item in items if item["quiz_kind"] == "사례"]
    assert cases
    learner.save_assessment("A", {"report": {"score": 1}})
    app.run()
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["수료율"] == "—"

    learner.save_quiz(cases, [item["answer_index"] for item in cases])
    app.run()
    rate = next(metric for metric in app.metric if metric.label == "수료율")
    assert rate.value == "100%" and rate.delta == "1/1명 수료"


def test_post_quiz_alone_does_not_finish_assessment(make_app):
    """UAT(광우님): 사후 문항만 내도 9/9단계, 수료로 보이던 문제. 종합 평가까지 마쳐야 학습 결과가 열립니다."""
    app = start_new_learner(make_app())
    unlock_all(app)          # 사후 문항 제출(db_course_complete)까지만 한 상태
    app.session_state["learn_page"] = "학습 평가"
    app.run()
    assert not errors(app)
    locked = [button.label for button in app.sidebar.button if button.disabled]
    # UAT 4차: 잠긴 메뉴에는 자물쇠 표시가 붙습니다.
    assert f"🔒 {MENU_RESULTS}" in locked
    progress = app.sidebar.get("progress")[0].proto.text
    assert "학습 평가" in progress and not progress.startswith(f"진행 {len(ALL_MENUS)}/")


def test_training_lists_all_four_practice_cases(make_app):
    """UAT 3차: 사례 문항은 판단 연습 4건을 모두 저장해야 열리므로, 대응 훈련에서 4건을 모두 고를 수 있어야 합니다.
    선택 학습(A~E)은 진행 단계 수에 넣지 않습니다."""
    app = start_new_learner(make_app())
    unlock_all(app)
    app.session_state["learn_page"] = "대응 훈련"
    app.run()
    assert not errors(app)
    choices = next(box for box in app.selectbox if box.label == "판단 연습 사례").options
    assert len(choices) == 4 and any("베어링" in c for c in choices) and any("압하율" in c for c in choices)
    progress = app.sidebar.get("progress")[0].proto.text
    assert progress.startswith("진행 ") and f"/{len(ALL_MENUS) - 1}단계" in progress


@pytest.mark.parametrize("menu", ALL_MENUS)
def test_sidebar_guide_for_every_screen(make_app, menu, monkeypatch):
    """UAT 4차 길라잡이: 모든 화면에 캐릭터 길라잡이가 들어가고, 사이드바 글 상자는 없습니다(12/14)."""
    import course
    monkeypatch.setattr(course.Course, "assessment_finished", lambda self: True)
    app = start_new_learner(make_app())
    unlock_all(app)
    app.session_state["learn_page"] = menu
    app.run()
    assert not errors(app)
    assert not any("길라잡이 ·" in block.value for block in app.sidebar.markdown)
    assert any("rw-mascot" in html.proto.body and menu in html.proto.body for html in app.get("html"))



def test_locked_next_button_explains_how_to_open(make_app):
    """UAT 4차 디자인 검토: 꺼진 '다음' 버튼 바로 아래에 여는 조건이 보입니다."""
    app = start_new_learner(make_app())
    assert not errors(app)
    next_button = next(b for b in app.button if b.label.startswith("다음 · "))
    assert next_button.disabled
    assert any(c.value.startswith("🔒 ") for c in app.caption)


def test_analysis_question_comes_before_3d_and_shows_answer_label(make_app):
    """UAT 4차 디자인 검토: 비교 문제가 3D보다 먼저 나오고, 비교를 저장한 뒤 '원본 정답'이 뜻 풀이와 함께 보입니다."""
    from course import MENU_ANALYSIS
    app = start_new_learner(make_app())
    unlock_all(app)
    app.session_state["learn_page"] = MENU_ANALYSIS
    app.run()
    assert not errors(app)
    assert not app.toggle(key="analysis_show_3d").value
    case_id = app.session_state["analysis_id"]
    app.session_state["analysis_evidence"] = {case_id: (1, "force", "메모", "확인")}
    app.run()
    assert not errors(app)
    texts = [block.value for block in app.markdown]
    assert any(text.startswith("원본 정답 · ") for text in texts)
    assert not any("원본 라벨" in text for text in texts)


def test_training_practice_starts_at_fixed_position(make_app):
    """대응 훈련 판단 연습도 정답 위치가 아니라 S1 압하율에서 시작하고, 학습자가 위치를 바꿉니다."""
    app = start_new_learner(make_app())
    unlock_all(app)
    app.session_state["learn_page"] = "대응 훈련"
    app.run()
    assert not errors(app)
    picker = next(s for s in app.selectbox if s.label == "판단 연습 사례")
    for case_id in ("D6-14233", "D6-14680", "D6-07943", "D6-03000"):
        picker = next(s for s in app.selectbox if s.label == "판단 연습 사례")
        picker.set_value(case_id).run()
        heads = [m.value for m in app.markdown if m.value.startswith("**S")]
        assert heads and heads[0] == "**S1 · 압하율**", case_id
    app.radio(key="practice_stand_D6-03000").set_value(2).run()
    app.selectbox(key="practice_variable_D6-03000").set_value("motor_power").run()
    assert not errors(app)
    assert any(m.value == "**S2 · 모터 출력**" for m in app.markdown)


def test_question_helper_lists_faq_above_question_box(make_app, monkeypatch):
    """공정 질문 도우미: 자주 묻는 질문 목록을 누르면 그 답이 대화에 바로 나옵니다."""
    monkeypatch.delenv("ROLL_WATCH_OPENAI_API_KEY", raising=False)
    app = make_app()
    start_new_learner(app)
    faq = next(b for b in app.button if b.label == "냉간압연이 뭐예요?")
    faq.click()
    app.run()
    assert not app.exception
    assert any("다섯 스탠드" in m.value for m in app.markdown)
    assert any(t.label == "냉간압연이나 공정 용어에 대해 물어보세요" for t in app.text_input)


@pytest.mark.parametrize("menu", ["사전 문항", "학습 평가"])
def test_question_helper_is_locked_during_quizzes(make_app, monkeypatch, menu):
    """평가를 푸는 동안에는 질문 도우미로 답을 찾지 못하게 잠급니다 (사전·사후 비교 보호)."""
    monkeypatch.delenv("ROLL_WATCH_OPENAI_API_KEY", raising=False)
    app = start_new_learner(make_app())
    unlock_all(app)
    app.session_state["learn_page"] = menu
    app.run()
    assert not errors(app)
    assert app.session_state["learn_page"] == menu
    assert not any(t.label == "냉간압연이나 공정 용어에 대해 물어보세요" for t in app.text_input)
    assert not any(b.label == "냉간압연이 뭐예요?" for b in app.button)
    assert any("평가를 푸는 동안에는" in c.value for c in app.caption)


def test_trainer_overview_shows_stages_idle_learners_and_hides_tests(make_app, tmp_path, monkeypatch):
    """교육 담당자 1단계 개선: 단계별 인원, 멈춘 학습자, 수료 인원, 시험 학습자 빼기."""
    import sqlite3

    import records_db
    from db_bridge import BASE
    from records_db import open_study
    from trainer_access import _code_digest

    app = make_app()
    code = "TESTLEAD1234ABCD"
    app.secrets["training_staff"] = {"lead": {"code": code, "all_learners": True}}
    monkeypatch.setattr(records_db.st, "secrets", {})
    path = tmp_path / "learning_records.db"
    store = open_study(path, seed_path=BASE / "local.db")
    store.issue_session("오래 쉰 학습자")
    store.issue_session("[시험] 점검")
    store.issue_session("TEST_다빈_02")
    with sqlite3.connect(path) as db:
        db.execute("UPDATE learning_session SET started_at = '2020-01-01 09:00:00' WHERE alias = '오래 쉰 학습자'")
        db.execute("""UPDATE learning_activity SET last_activity_at = '2020-01-01 09:00:00' WHERE session_key =
                      (SELECT session_key FROM learning_session WHERE alias = '오래 쉰 학습자')""")
    app.session_state["training_login"] = ("lead", _code_digest(code))
    app.session_state["trainer_menu"] = "교육 현황"
    app.run()
    assert not errors(app)
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["수료"] == "0명"
    tables = [frame.value for frame in app.dataframe]
    stages = next(table for table in tables if "단계" in table.columns)
    hidden_count = stages.loc[stages["단계"] == "냉간압연 미리보기", "인원"].item()
    idle = next(table for table in tables if "쉰 날" in table.columns)
    assert "오래 쉰 학습자" in idle["닉네임"].tolist()
    assert "[시험] 점검" not in idle["닉네임"].tolist()
    assert "TEST_다빈_02" not in idle["닉네임"].tolist()

    # 시험 학습자([시험], TEST_)를 다시 넣으면 '냉간압연 미리보기'가 두 명 늘어납니다.
    app.sidebar.toggle(key="trainer_hide_tests").set_value(False).run()
    stages = next(frame.value for frame in app.dataframe if "단계" in frame.value.columns)
    assert stages.loc[stages["단계"] == "냉간압연 미리보기", "인원"].item() == hidden_count + 2


def test_trainer_learner_list_shows_access_codes(make_app, tmp_path, monkeypatch):
    """12/14 요청: 교육 담당자가 학습자 기록에서 학습 코드를 보고, 코드로도 찾을 수 있습니다."""
    import records_db
    from db_bridge import BASE
    from records_db import open_study
    from study_session import format_code
    from trainer_access import _code_digest

    app = make_app()
    code = "TESTLEAD1234ABCD"
    app.secrets["training_staff"] = {"lead": {"code": code, "all_learners": True}}
    monkeypatch.setattr(records_db.st, "secrets", {})
    store = open_study(tmp_path / "learning_records.db", seed_path=BASE / "local.db")
    learner = format_code(store.issue_session("코드 확인 학습자").access_code())
    store.issue_session("다른 학습자")
    app.session_state["training_login"] = ("lead", _code_digest(code))
    app.session_state["trainer_menu"] = "학습자 기록"
    app.run()
    assert not errors(app)
    table = next(frame.value for frame in app.dataframe if "학습 코드" in frame.value.columns)
    assert learner in table["학습 코드"].tolist()

    app.text_input[0].set_value(learner.replace("-", "").lower()).run()
    table = next(frame.value for frame in app.dataframe if "학습 코드" in frame.value.columns)
    assert table["닉네임"].tolist() == ["코드 확인 학습자"]


def test_trainer_review_shows_criteria_and_opens_next_report(make_app, tmp_path, monkeypatch):
    """제출물 검토: 인계 보고 옆에 피드백 기준이 보이고, 저장하면 남은 제출물이 바로 열립니다."""
    import json

    import records_db
    from db_bridge import BASE
    from records_db import open_study
    from trainer_access import _code_digest

    app = make_app()
    code = "TESTLEAD1234ABCD"
    app.secrets["training_staff"] = {"lead": {"code": code, "all_learners": True}}
    monkeypatch.setattr(records_db.st, "secrets", {})
    store = open_study(tmp_path / "learning_records.db", seed_path=BASE / "local.db")
    learner = store.issue_session("보고 작성자")
    reports = {case_id: {"judgment": "판단 보류", "memo": f"{case_id} 메모", "reviewed": False, "submission_id": case_id}
               for case_id in ("D6-00001", "D6-00002")}
    assert learner.save_progress(json.dumps({"reports": reports}), 1)
    app.session_state["training_login"] = ("lead", _code_digest(code))
    app.session_state["trainer_menu"] = "제출물 검토"
    app.run()
    assert not errors(app)
    assert any("검토 대기 2건" in caption.value for caption in app.caption)
    assert any("피드백 기준" in block.value for block in app.markdown)
    first = next(box for box in app.selectbox if box.label == "검토할 제출물").value

    next(area for area in app.text_area if area.label == "인계 보고 피드백").input("수치 비교가 정확해요.")
    next(button for button in app.button if button.label == "검토 완료").click()
    app.run()
    assert not errors(app)
    assert any("남은 검토 대기" in message.value for message in app.success)
    assert any("검토 대기 1건" in caption.value for caption in app.caption)
    assert next(box for box in app.selectbox if box.label == "검토할 제출물").value != first


def test_start_screen_shows_brand_name(make_app):
    app = make_app()
    app.run()
    texts = " ".join(c.value for c in app.caption)
    assert "압파(압연의 파트너)" in texts
