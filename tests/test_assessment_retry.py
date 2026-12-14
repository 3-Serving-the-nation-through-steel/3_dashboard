"""종합 평가: 제출 뒤 틀린 문항과 정답 표시, 연습용 다시 풀기."""
from streamlit.testing.v1 import AppTest


def _script():
    import streamlit as st
    from data_utils import load_cases
    from learning import show_assessment

    cases = {case["id"]: case for case in load_cases()["cases"]}
    show_assessment(cases, lambda page: None, save_assessment=None, title=False)


def _submitted_attempt():
    from data_utils import load_cases
    from learning import ASSESSMENT_CASES, STAGE_ORDER, _first_answer_key

    cases = {case["id"]: case for case in load_cases()["cases"]}
    comparison_id = ASSESSMENT_CASES["A"][0]
    response = {"order": list(reversed(STAGE_ORDER)), "roll": "강판을 감는다",
                "terms": ["압연력", "장력", "토크", "모터 출력"],
                "product": cases[comparison_id]["prod"], "stand": 4}
    return {"report": "보고", "first_scores": [0, 20, 5], "ai_score": 10, "case_ids": ["x", "y"],
            "evidence": "근거", "follow_up": "확인", "answer_key": _first_answer_key(response, cases[comparison_id])}


def test_wrong_answers_show_correct_answer_and_retry_is_practice_only():
    app = AppTest.from_function(_script, default_timeout=30)
    attempt = _submitted_attempt()
    app.session_state["learning_attempts"] = {"A": attempt}
    app.run()
    assert not app.exception
    table = app.dataframe[0].value
    order = table[table["문항"] == "강판이 이동하는 순서"].iloc[0]
    assert order["채점"] == "❌ 틀림" and order["정답"].startswith("입측 → 스탠드 1")
    assert (table[table["문항"].str.startswith("용어")]["채점"] == "⭕ 맞음").all()

    app.button(key="assessment_retry_start").click().run()
    assert any("다시 풀기 (연습)" in header.value for header in app.subheader)
    assert app.session_state["learning_attempts"]["A"] is not None
    assert app.session_state["learning_attempts"]["A"]["report"] == "보고"  # 처음 제출은 그대로

    app.button(key="assessment_retry_cancel").click().run()
    assert "assessment_retry" not in app.session_state
