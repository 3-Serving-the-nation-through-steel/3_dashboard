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
    assert label_names(["Anomaly_Electric_2"]) == "전동기 이상 · Stand 2"
