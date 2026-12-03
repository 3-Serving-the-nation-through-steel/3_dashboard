"""사례 판단 연습과 A·B형 파일럿 교육 평가."""

import json
import math

import pandas as pd
import streamlit as st

from data_utils import CLASS_NAMES, VARIABLES, display_value, label_names


PRACTICE_CASES = {
    "D3-14309": (3, "torque"),
    "D3-14760": (4, "force"),
    "D3-14646": (2, "motor_power"),
}
ASSESSMENT_CASES = {
    "A": ("D3-16972", "D3-14218", 5, "gap"),
    "B": ("D3-18980", "D3-14575", 3, "force"),
}
RESERVED_CASE_IDS = frozenset(case_id for form in ASSESSMENT_CASES.values() for case_id in form[:2])
STAGE_ORDER = ("입측", "스탠드 1", "스탠드 2", "스탠드 3", "스탠드 4", "스탠드 5", "출측")
TERM_QUESTIONS = {
    "강판을 누르는 힘": "압연력",
    "강판을 길이 방향으로 당기는 힘": "장력",
    "롤을 돌리는 힘의 효과": "토크",
    "전동기가 전기 에너지를 사용하는 속도": "모터 동력",
}
TERM_CHOICES = ("토크", "모터 동력", "장력", "압연력")
GOALS = ("공정 순서", "용어 이해", "정상 비교", "AI 해석", "관측 보고")
WEIGHTS = (15, 20, 25, 20, 20)
PASS_SCORE = 80
REVIEW_CRITERIA = (
    "예비 판단에 수치 근거와 추가 확인 항목이 모두 있습니다.",
    "보고에 사례 ID와 스탠드 위치가 있습니다.",
    "보고에 변수, 관측값, 같은 위치의 정상 참고값이 있습니다.",
    "보고에 판단의 한계 또는 아직 모르는 점이 있습니다.",
    "담당자에게 확인을 요청했고, 임의 조작이나 재가동을 제안하지 않았습니다.",
)
RETRAINING = {
    "공정 순서": ("정상 공정 이해", "그림의 입측부터 출측까지 한 번씩 누른 뒤 순서와 작업 롤의 역할을 입으로 설명하세요."),
    "용어 이해": ("공정 용어 사전", "힘을 누르기·당기기·돌리기로 나눠 각각 압연력·장력·토크와 연결하세요. 모터 동력의 단위도 찾아보세요."),
    "정상 비교": ("정상 공정 이해", "같은 제품군과 스탠드에서 관측값과 참고값을 다시 읽으세요. 상대편차는 기준값으로 나누고, 압하율의 %p 차이는 두 값의 뺄셈으로 구합니다."),
    "AI 해석": ("대응 훈련", "연습 사례의 AI 예측과 원본 라벨을 두 칸에 따로 적고 오탐·미탐을 설명하세요."),
    "관측 보고": ("대응 훈련", "사례·위치, 관측값·참고값, 판단의 한계·담당자 확인 요청을 세 문장으로 다시 써 보세요."),
}


def _next_step():
    st.session_state.scroll_to_page_top = True
    st.rerun()


def _expected_measurements(case):
    force = case["stands"][3]["force"]
    reduction = case["stands"][3]["reduction"]
    return {
        "product": case["prod"],
        "stand": 4,
        "observed": force["val"],
        "reference": force["ref"],
        "deviation": (force["val"] - force["ref"]) / force["ref"] * 100,
        "reduction_points": (reduction["val"] - reduction["ref"]) * 100,
    }


def score_first_section(response, case):
    mismatches = [index for index, (answer, expected) in enumerate(zip(response["order"], STAGE_ORDER))
                  if answer != expected]
    same_length = len(response["order"]) == len(STAGE_ORDER)
    if same_length and not mismatches:
        order_score = 10
    elif same_length and len(mismatches) == 2 and mismatches[1] - mismatches[0] == 1:
        order_score = 5
    else:
        order_score = 0
    process_score = order_score + 5 * (response["roll"] == "강판을 눌러 두께를 줄인다")
    term_score = 5 * sum(answer == expected for answer, expected in zip(response["terms"], TERM_QUESTIONS.values()))
    expected = _expected_measurements(case)
    comparison_score = 5 * sum((
        response["product"] == expected["product"] and response["stand"] == expected["stand"],
        response["observed"] == expected["observed"],
        response["reference"] == expected["reference"],
        _matches_signed_value(response["deviation"], expected["deviation"], .5),
        _matches_signed_value(response["reduction_points"], expected["reduction_points"], .1),
    ))
    return [process_score, term_score, comparison_score]


def _matches_signed_value(answer, expected, tolerance):
    return answer is not None and answer * expected > 0 and math.isclose(answer, expected, rel_tol=0, abs_tol=tolerance)


def score_ai_section(response, case):
    prediction_ok = response["prediction"] == ("이상" if case["pred"] else "정상")
    label_ok = response["label"] == ("이상" if case["labels"] else "정상")
    class_ok = response["outcome"] == CLASS_NAMES[case["kind"]]
    return 5 * sum((prediction_ok, label_ok, class_ok)), prediction_ok and label_ok


def review_score(attempt, checks, feedback):
    scores = [*attempt["first_scores"], attempt["ai_score"] + 5 * checks[0], 5 * sum(checks[1:])]
    required = bool(attempt["ai_required"] and checks[-1])
    return {
        "scores": scores,
        "total": sum(scores),
        "passed": sum(scores) >= PASS_SCORE and required,
        "checks": checks,
        "feedback": feedback,
    }


def show_learning_goals():
    with st.expander("교육 목표와 학습 순서"):
        st.write("공정 그림에서 강판의 위치를 찾고, 같은 제품군의 정상값과 비교한 뒤, 무엇을 봤는지 선임에게 설명하는 것이 목표입니다.")
        st.markdown(
            "1. 정상 공정 이해에서 강판이 지나는 순서와 주요 수치를 읽습니다.\n"
            "2. 용어 사전과 이상 사례 분석에서 값이 달라지는 이유를 연습합니다.\n"
            "3. 대응 훈련에서 먼저 판단을 적고 AI 결과와 비교합니다.\n"
            "4. 학습 평가에서 처음 보는 사례를 풀고, 보완할 내용이 있으면 복습 후 새 사례로 다시 평가합니다."
        )


def _variable_text(variable, value):
    precision = {"force": 0, "torque": 0, "gap": 3}.get(variable, 2)
    return f"{display_value(variable, value):,.{precision}f}"


def _case_table(case, stand, variables):
    st.write(f"**{case['id']}** · 제품군 {case['prod']} · 스탠드 {stand}")
    st.caption(f"입측 {case['entry']['thickness']:g} mm → 출측 {case['exit']['thickness']:g} mm · 같은 제품군과 같은 스탠드의 참고값")
    sample = case["stands"][stand - 1]
    st.table(pd.DataFrame([
        {
            "변수": VARIABLES[variable][0], "단위": VARIABLES[variable][1],
            "관측값": _variable_text(variable, sample[variable]["val"]),
            "정상 참고값": _variable_text(variable, sample[variable]["ref"]),
        }
        for variable in variables
    ]))


def _show_ai(case, *, include_outcome=False):
    prediction, label = st.columns(2)
    prediction.markdown(f"**AI 예측**\n\n{'이상' if case['pred'] else '정상'} ({case['p']:.3f})")
    label.markdown(f"**원본 라벨**\n\n{label_names(case['labels']) if case['labels'] else '정상'}")
    if include_outcome:
        st.info(f"두 결과를 비교하면 **{CLASS_NAMES[case['kind']]}**입니다.")


def show_judgment_practice(cases):
    available = [case_id for case_id in PRACTICE_CASES if case_id in cases]
    if not available:
        return
    st.subheader("공정값을 보고 먼저 판단하기")
    st.caption("수치를 정상 참고값과 비교하고, 지금 알 수 있는 것과 더 확인할 것을 적어 보세요.")
    case_id = st.selectbox("판단 연습 사례", available, key="judgment_case")
    case = cases[case_id]
    stand, variable = PRACTICE_CASES[case_id]
    _case_table(case, stand, (variable,))
    judgments = st.session_state.setdefault("practice_judgments", {})
    if case_id in judgments:
        st.write("**내 판단 근거**")
        st.text(judgments[case_id])
        _show_ai(case, include_outcome=True)
        st.caption("관찰한 차이와 AI 판정을 각각 설명해 보세요.")
        return
    with st.form(f"practice_judgment_{case_id}"):
        memo = st.text_area("판단 근거와 추가로 확인할 것", max_chars=800)
        submitted = st.form_submit_button("판단 제출하고 결과 보기", type="primary")
    if submitted:
        if memo.strip():
            judgments[case_id] = memo.strip()
            st.rerun()
        else:
            st.warning("관찰한 수치와 추가로 확인할 사항을 적어 주세요.")


def _first_section(form, attempt, comparison_case, ai_case, stand, variable):
    st.subheader("공정·용어·정상 비교")
    _case_table(comparison_case, 4, ("force", "reduction"))
    st.subheader("AI 공개 전 관찰 카드")
    _case_table(ai_case, stand, (variable,))
    with st.form(f"assessment_first_{form}"):
        order = st.multiselect(
            "강판이 이동하는 순서대로 7개 위치를 선택하세요.",
            ["스탠드 2", "출측", "스탠드 4", "입측", "스탠드 1", "스탠드 5", "스탠드 3"],
        )
        roll = st.radio("작업 롤의 역할", ["강판을 감는다", "강판을 눌러 두께를 줄인다", "강판의 폭을 측정한다"], index=None)
        st.markdown("**설명에 맞는 공정 용어**")
        terms = [st.selectbox(question, TERM_CHOICES, index=None) for question in TERM_QUESTIONS]
        st.markdown("**첫 사례의 비교값을 읽어 보세요**")
        left, right = st.columns(2)
        product = left.selectbox("제품군", range(4), index=None)
        selected_stand = right.selectbox("스탠드 위치", range(1, 6), index=None)
        observed = left.number_input("압연력 관측값 (N)", min_value=0, step=1, value=None)
        reference = right.number_input("압연력 참고값 (N)", min_value=0, step=1, value=None)
        deviation = left.number_input("압연력의 참고값 대비 편차 (%)", step=.1, value=None, format="%.2f")
        reduction_points = right.number_input("압하율 차이 (관측−참고, %p)", step=.01, value=None, format="%.2f")
        st.markdown("**둘째 사례의 예비 판단**")
        evidence = st.text_area("관측한 사실과 판단 근거", max_chars=800)
        follow_up = st.text_area("추가로 확인할 항목", max_chars=600)
        submitted = st.form_submit_button("답안 제출하고 AI·원본 라벨 보기", type="primary")
    if submitted:
        fields = (roll, *terms, product, selected_stand, observed, reference, deviation, reduction_points)
        if len(order) != len(STAGE_ORDER) or None in fields or not evidence.strip() or not follow_up.strip():
            st.warning("공정 위치 7개를 선택하고 답안과 예비 판단을 모두 입력해 주세요.")
            return
        response = {
            "order": order, "roll": roll, "terms": terms, "product": product, "stand": selected_stand,
            "observed": observed, "reference": reference, "deviation": deviation, "reduction_points": reduction_points,
        }
        attempt.update({
            "first_scores": score_first_section(response, comparison_case), "first_answers": response,
            "evidence": evidence.strip(), "follow_up": follow_up.strip(),
            "case_ids": [comparison_case["id"], ai_case["id"]],
        })
        _next_step()


def _second_section(form, attempt, ai_case, stand, variable):
    st.subheader("AI 해석과 관측 보고")
    _case_table(ai_case, stand, (variable,))
    _show_ai(ai_case)
    with st.form(f"assessment_second_{form}"):
        left, right = st.columns(2)
        prediction = left.radio("AI가 내린 판단", ("정상", "이상"), index=None, horizontal=True)
        label = right.radio("원본 라벨의 판단", ("정상", "이상"), index=None, horizontal=True)
        outcome = st.selectbox("두 결과를 비교하면?", tuple(CLASS_NAMES.values()), index=None)
        report = st.text_area(
            "멘토에게 전달할 관측 보고", max_chars=1200,
            placeholder="사례와 위치 / 관측값과 정상 참고값 / 판단의 한계와 확인 요청",
        )
        submitted = st.form_submit_button("최종 답안 제출", type="primary")
    if submitted:
        if None in (prediction, label, outcome) or not report.strip():
            st.warning("AI와 원본 라벨의 판단을 각각 선택하고 관측 보고를 작성해 주세요.")
            return
        response = {"prediction": prediction, "label": label, "outcome": outcome}
        score, required = score_ai_section(response, ai_case)
        attempt.update({"ai_score": score, "ai_required": required, "ai_answers": response, "report": report.strip()})
        _next_step()


def _result(form, attempt):
    review = attempt.get("review")
    if review is None:
        st.info(f"{form}형 교육 담당자 채점 대기 · 자동 채점 {sum(attempt['first_scores']) + attempt['ai_score']}/75점")
        return
    status = "수료" if review["passed"] else "보완 필요"
    st.metric(f"{form}형 · {status}", f"{review['total']}/100점")
    st.caption("수료 기준 80점 이상 · AI 예측과 원본 라벨을 각각 구분 · 담당자 확인 요청과 권한 범위 준수")
    st.table(pd.DataFrame({"항목": GOALS, "받은 점수": review["scores"], "배점": WEIGHTS}))
    st.write("**교육 담당자 피드백**")
    st.text(review["feedback"])


def _mentor_review(attempts):
    submitted_forms = [form for form, attempt in attempts.items() if "report" in attempt]
    if not submitted_forms:
        st.info("이 브라우저에 교육생이 제출한 평가가 표시됩니다.")
        return
    pending = next((form for form in submitted_forms if "review" not in attempts[form]), submitted_forms[-1])
    form = st.selectbox(
        "채점할 평가", submitted_forms, index=submitted_forms.index(pending),
        format_func=lambda value: f"{value}형", key="review_form",
    )
    attempt = attempts[form]
    _result(form, attempt)
    if "review" in attempt:
        return
    st.caption(f"평가 사례 {' / '.join(attempt['case_ids'])}")
    with st.expander("제출한 답안과 관측 보고", expanded=True):
        st.write("**예비 판단의 근거**")
        st.text(attempt["evidence"])
        st.write("**추가 확인 항목**")
        st.text(attempt["follow_up"])
        st.write("**관측 보고**")
        st.text(attempt["report"])
    with st.form(f"mentor_review_{form}"):
        st.markdown("**충족한 항목만 선택하세요. 항목마다 5점입니다.**")
        checks = [st.checkbox(criterion) for criterion in REVIEW_CRITERIA]
        feedback = st.text_area("채점 근거와 피드백", max_chars=1200)
        submitted = st.form_submit_button("채점 저장", type="primary")
    if submitted:
        if not feedback.strip():
            st.warning("신입에게 전달할 채점 근거와 피드백을 입력해 주세요.")
            return
        attempt["review"] = review_score(attempt, checks, feedback.strip())
        _next_step()


def _retraining(attempt, change_page, *, final=False):
    st.subheader("오답별 복습")
    scores = attempt["review"]["scores"]
    for goal, score, weight in zip(GOALS, scores, WEIGHTS):
        if score < weight:
            page, activity = RETRAINING[goal]
            with st.container(border=True):
                st.markdown(f"**{goal}**")
                st.write(activity)
                st.button(f"{goal} 복습 열기", key=f"retrain_{goal}", on_click=change_page, args=(page,))
    if final:
        st.info("재평가 피드백을 바탕으로 교육 담당자와 추가 연습을 진행하세요.")
        return
    with st.form("retraining_confirmation"):
        done = st.checkbox("위 과제의 복습을 마쳤습니다.")
        submitted = st.form_submit_button("새 사례로 재평가 시작", type="primary")
    if submitted:
        if not done:
            st.warning("복습을 먼저 완료해 주세요.")
            return
        attempt["retraining_done"] = True
        _next_step()


def show_assessment(cases, change_page, *, require_login=False):
    st.title("학습 평가")
    st.caption("A형 첫 평가 · 미달 시 복습 후 B형 재평가 · 같은 브라우저에서 교육 담당자가 서술 답안을 채점합니다.")
    attempts = st.session_state.setdefault("learning_attempts", {})
    if st.session_state.role == "trainer":
        _mentor_review(attempts)
        return
    if not RESERVED_CASE_IDS.issubset(cases):
        st.warning("평가 사례를 열 수 없습니다. 평가에 필요한 코일이 데이터 파일에 들어 있는지 확인해 주세요.")
        return
    first = attempts.setdefault("A", {})
    form = "A"
    if "review" in first and not first["review"]["passed"]:
        if not first.get("retraining_done"):
            _result("A", first)
            _retraining(first, change_page)
            return
        form = "B"
    attempt = attempts.setdefault(form, {})
    if "report" in attempt:
        _result(form, attempt)
        if form == "B" and "review" in attempt and not attempt["review"]["passed"]:
            _retraining(attempt, change_page, final=True)
        elif "review" not in attempt:
            if require_login:
                st.write("같은 브라우저 탭에서 로그아웃한 뒤 교육 담당자 계정으로 로그인하면 채점할 수 있습니다.")
            else:
                st.write("같은 브라우저 탭의 왼쪽에서 **교육 담당자 모드**를 누르면 채점할 수 있습니다.")
        return
    st.subheader(f"{form}형 {'첫 평가' if form == 'A' else '재평가'}")
    comparison_id, ai_id, stand, variable = ASSESSMENT_CASES[form]
    if "first_scores" not in attempt:
        _first_section(form, attempt, cases[comparison_id], cases[ai_id], stand, variable)
    else:
        _second_section(form, attempt, cases[ai_id], stand, variable)


def show_assessment_results():
    submitted = {form: attempt for form, attempt in st.session_state.get("learning_attempts", {}).items() if "report" in attempt}
    if not submitted:
        return
    st.subheader("교육 평가 기록")
    for form, attempt in submitted.items():
        with st.expander(f"{form}형 {'첫 평가' if form == 'A' else '재평가'}", expanded=True):
            _result(form, attempt)
    st.download_button(
        "평가 기록 다운로드", json.dumps(submitted, ensure_ascii=False, indent=2),
        file_name="roll_watch_assessment.json", mime="application/json",
    )
