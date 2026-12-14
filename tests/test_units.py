"""화면 없이 확인할 수 있는 계산과 규칙."""
from coil_views import deviation_pct
from course import (
    MENU_GLOSSARY, MENU_JOURNEY, MENU_NORMAL, MENU_PRE_QUIZ, MENU_PREVIEW, MENU_RESULTS, build_menus, first_locked,
)
from data_utils import load_cases, source_label


def test_menus_include_optional_steps_only_when_available():
    assert MENU_PRE_QUIZ not in build_menus(False, False)
    assert MENU_JOURNEY not in build_menus(False, False)
    full = build_menus(True, True)
    assert full[0] == MENU_PREVIEW and full[-1] == MENU_RESULTS
    assert full.index(MENU_GLOSSARY) < full.index(MENU_JOURNEY)


def test_first_locked_stops_at_first_unfinished_step():
    menus = build_menus(True, False)
    gates = {menu: False for menu in menus}
    assert first_locked(menus, gates) == 0
    gates.update({MENU_PREVIEW: True, MENU_PRE_QUIZ: True})
    assert menus[first_locked(menus, gates)] == MENU_NORMAL
    assert first_locked(menus, {menu: True for menu in menus}) == len(menus) - 1


def test_deviation_pct_rounds_and_drops_negative_zero():
    assert deviation_pct(-0.04) == 0.0 and str(deviation_pct(-0.04)) == "0.0"
    assert deviation_pct(21.649) == 21.6


def test_source_label_uses_file_and_dataset_numbers():
    assert source_label({"cases": [{"id": "D3-1"}, {"id": "D5-2"}, {"id": "X"}], "source": "cases.json"}) \
        == "cases.json · TCM Dataset 3, 5"
    assert source_label({"cases": [{"id": "X"}]}) == "사례 파일"


def test_load_cases_returns_valid_data():
    data = load_cases()
    assert data["cases"] and data["source"] in ("cases.json", "예제 데이터")
    assert all(len(case["stands"]) == 5 for case in data["cases"])


def test_load_cases_falls_back_to_sample_data(tmp_path, monkeypatch):
    import data_utils

    monkeypatch.setattr(data_utils, "BASE", tmp_path)  # data/cases.json이 없는 저장소 상태
    data = data_utils.load_cases()
    assert data["source"] == "예제 데이터"
    assert source_label(data).startswith("예제 데이터 · TCM Dataset")


def test_completion_needs_seven_of_ten_post_answers():
    """BUG-06: 사후 문항 10개 중 7개(70%) 이상 맞히면 수료입니다."""
    from types import SimpleNamespace

    from course_quiz import completion, pass_needed

    assert pass_needed(10) == 7
    items = [{"quiz_id": n} for n in range(10)]
    answers = lambda right: {n: SimpleNamespace(is_correct=n < right) for n in range(10)}
    assert completion(items, answers(7))["passed"]
    assert not completion(items, answers(6))["passed"]
    assert completion(items, {}) is None


def test_josa_and_label_names_read_naturally():
    """어색한 조사와 Anomaly_ 같은 원본 라벨이 화면에 그대로 나오지 않습니다."""
    from data_utils import josa, label_names

    assert josa("‘다음 · 사전 문항’", "을", "를") == "‘다음 · 사전 문항’을"
    assert josa("롤 간격", "은", "는") == "롤 간격은"
    assert josa("토크", "은", "는") == "토크는"
    assert label_names(["Anomaly_Electric_2"]) == "전동기 이상 · S2"


def test_record_reads_are_reused_until_something_is_saved(tmp_path, monkeypatch):
    """속도 개선: 한 화면 안에서 같은 조회는 DB에 한 번만 가고, 저장하면 다시 읽습니다."""
    import records_db
    from db_bridge import BASE, course_quiz_items

    # 실제 secrets.toml(팀 외부 DB)을 읽지 않게 비웁니다.
    monkeypatch.setattr(records_db.st, "secrets", {})
    store = records_db.open_study(tmp_path / "records.db", seed_path=BASE / "local.db")
    assert store.backend_label == "로컬 SQLite"
    learner = store.issue_session("캐시시험")
    trips = []
    original = learner._transaction
    monkeypatch.setattr(learner, "_transaction", lambda write=True: trips.append(write) or original(write))

    assert learner.access_code()            # 발급할 때 받은 코드를 그대로 씀
    assert not learner.has_judgment("D6-14233") and not learner.has_judgment("D6-14680")
    assert learner.quiz_answers() == {} and learner.quiz_answers() == {}
    assert len(trips) == 2                   # 판단 목록 1번 + 문항 응답 1번

    item = course_quiz_items(BASE / "service.db")[0]
    learner.save_quiz([item], [item["answer_index"]])
    assert learner.quiz_answers() == {item["quiz_id"]: 1}   # 저장 뒤에는 새로 읽음


def test_checkpoint_pools_are_well_formed():
    """UAT(정훈님): 단계마다 확인 문제 묶음에서 하나를 냅니다. 정답 번호가 보기 안에 있고 보기가 겹치지 않아야 합니다."""
    from study_tools import _CHECKPOINTS

    for key, pool in _CHECKPOINTS.items():
        assert len(pool) >= 3, key
        for question, options, correct, explanation in pool:
            assert 0 <= correct < len(options) and len(set(options)) == len(options), question
            assert explanation


def test_learner_text_hides_internal_names():
    """UAT(광우님): 교육 자료 본문과 문항 해설에 EDU-00, RFbaseline, 평가 B, 공통 모듈 같은 내부 코드명이 보이지 않습니다."""
    import re
    import sqlite3
    from db_bridge import BASE
    from learner_text import material_body, plain

    internal = re.compile(r"EDU-\d|RFbaseline|평가 [AB]\b|공통 모듈|단위 미기재|SHA256|quiz\.csv")
    with sqlite3.connect((BASE / "service.db").resolve().as_uri() + "?mode=ro", uri=True) as db:
        for (text,) in db.execute("SELECT explanation FROM quiz_item"):
            assert not internal.search(plain(text)), text
        for (body,) in db.execute("SELECT body_md FROM edu_content"):
            assert not internal.search(material_body(body))
    assert plain("같은 데이터(평가 A)에서는") == "같은 데이터에서는"


def test_local_records_switch_overrides_external_db(monkeypatch, tmp_path):
    """UAT 4차: secrets에 팀 외부 DB가 있어도 local_records 설정이면 로컬 SQLite를 씁니다."""
    import records_db
    from db_bridge import BASE

    fake = {"connections": {"records": {"url": "postgresql://example.invalid/db"}}, "local_records": True}
    monkeypatch.setattr(records_db.st, "secrets", fake)
    monkeypatch.delenv("ROLL_WATCH_LOCAL_RECORDS", raising=False)
    store = records_db.open_study(tmp_path / "records.db", seed_path=BASE / "local.db")
    assert store.backend_label == "로컬 SQLite"

    monkeypatch.setattr(records_db.st, "secrets", {**fake, "local_records": False})
    monkeypatch.setenv("ROLL_WATCH_LOCAL_RECORDS", "1")
    assert records_db.local_records_forced()
    monkeypatch.delenv("ROLL_WATCH_LOCAL_RECORDS")
    assert not records_db.local_records_forced()


def test_ai_score_is_explained_in_glossary_and_helper():
    from glossary import COMPARISON_TERMS
    from study_tools import _answer_terms

    assert "확률은 아닙니다" in COMPARISON_TERMS["AI 이상 점수"]
    titles = [title for title, _ in _answer_terms("AI 점수가 뭐야?")]
    assert titles[0] == "AI 이상 점수"


def test_mascot_has_a_step_and_target_for_every_task():
    import json
    from page_guide import GUIDE_TARGETS, PAGE_GUIDES, _MASCOT, mascot_steps

    assert "__GUIDE_DATA__" in _MASCOT.read_text(encoding="utf-8")
    for page, (tasks, unlock) in PAGE_GUIDES.items():
        steps = mascot_steps(page)
        assert len(steps) == len(tasks) + bool(unlock)
        assert all(step["targets"] for step in steps), page
        assert len(GUIDE_TARGETS[page]) == len(tasks), page
    # Streamlit의 HTML 정리기가 script를 지우지 않도록 script 안에 태그 모양 글자가 없어야 합니다.
    import re
    from page_guide import mascot_html
    html = mascot_html(json.dumps({"page": "x", "steps": mascot_steps(page)}, ensure_ascii=False))
    inner = html[html.index("<script>") + len("<script>"):html.rindex("</script>")]
    assert not re.search(r"<[/\w!]", inner)


def test_journey_mascot_explains_every_stage():
    """A~E 코일 학습: 단계(A~E)마다 그 단계에 맞는 말풍선과 가리킬 위치가 있습니다."""
    from page_guide import JOURNEY_STEPS, journey_mascot
    assert [name[0] for name, _ in JOURNEY_STEPS] == list("ABCDE")
    for step in range(len(JOURNEY_STEPS)):
        name, steps = journey_mascot(step)
        assert steps and all(item["html"] and item["targets"] for item in steps)
    assert "선택 학습" in journey_mascot(0)[1][-1]["html"]
    assert journey_mascot(99)[0].startswith("E")
