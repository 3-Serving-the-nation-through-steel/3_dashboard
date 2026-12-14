"""사례 판단 연습과 A·B형 파일럿 교육 평가."""

import json
import math

import pandas as pd
import streamlit as st

from data_utils import AI_NOTE, AI_SCORE_HELP, CLASS_NAMES, MODULE_NAMES, VARIABLES, display_value, josa, label_names
from records_db import RecordsError
from study_session import remembered_selectbox
from app_logging import get_logger

logger = get_logger("learning")


PRACTICE_CASES = {
    "D3-14309": (3, "torque"),
    "D3-14760": (4, "force"),
    "D3-14646": (2, "motor_power"),
}
REPORT_PRACTICE_EXAMPLE = (
    "예시 코일의 **S2에서 압연력**을 확인했습니다.",
    "**관측 11.0 MN, 정상 참고 10.0 MN**으로 관측값이 높았습니다.",
    "원인을 판단하려면 추가 자료가 필요합니다. **같은 위치의 압하율을 담당자와 확인하겠습니다.**",
)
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
    "전동기가 전기 에너지를 사용하는 속도": "모터 출력",
}
TERM_CHOICES = ("토크", "모터 출력", "장력", "압연력")
GOALS = ("공정 순서", "용어 이해", "정상 비교", "AI 해석", "관측 보고")
WEIGHTS = (15, 20, 25, 20, 20)
PASS_SCORE = 80
REVIEW_CRITERIA = (
    "예비 판단에서 관측값과 정상 참고값을 바르게 비교하고 추가 확인 항목을 제시했습니다.",
    "보고에 사례 ID와 스탠드 위치가 있습니다.",
    "보고에 변수, 관측값, 같은 위치의 정상 참고값이 있습니다.",
    "보고에 판단의 한계 또는 아직 모르는 점이 있습니다.",
    "담당자에게 확인을 요청했고, 임의 조작이나 재가동을 제안하지 않았습니다.",
)
RETRAINING = {
    "공정 순서": ("정상 공정 이해", "그림의 입측부터 출측까지 한 번씩 누른 뒤 순서와 작업 롤의 역할을 입으로 설명하세요."),
    "용어 이해": ("공정 용어 사전", "힘을 누르기·당기기·돌리기로 나눠 각각 압연력·장력·토크와 연결하세요. 모터 출력의 단위도 찾아보세요."),
    "정상 비교": ("정상 공정 이해", "같은 제품군과 스탠드의 참고값을 찾고, 압연력과 압하율의 관측값이 각각 더 높은지 낮은지 한 문장으로 설명해 보세요."),
    "AI 해석": ("대응 훈련", "연습 사례의 AI 예측과 원본 정답을 두 칸에 따로 적고 오탐·미탐을 설명하세요."),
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
    same_condition = response["product"] == expected["product"] and response["stand"] == expected["stand"]
    if "force_direction" in response:
        stand = expected["stand"]
        comparison_score = (
            5 * same_condition
            + 5 * (response["force_direction"] == _measurement(case, stand, "force")[3])
            + 5 * (response["reduction_direction"] == _measurement(case, stand, "reduction")[3])
            + 10 * (response["inference"] == COMPARISON_CONCLUSION)
        )
    else:
        # Preserve scoring for a learner who saved the previous version's comparison step.
        comparison_score = 5 * sum((
            same_condition,
            response["observed"] == expected["observed"],
            response["reference"] == expected["reference"],
            _matches_signed_value(response["deviation"], expected["deviation"], .5),
            _matches_signed_value(response["reduction_points"], expected["reduction_points"], .1),
        ))
    return [process_score, term_score, comparison_score]


def _matches_signed_value(answer, expected, tolerance):
    return answer is not None and (answer == expected == 0 or answer * expected > 0) and math.isclose(
        answer, expected, rel_tol=0, abs_tol=tolerance,
    )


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
    st.html("""
        <section class="rw-study-note" aria-labelledby="normal-learning-goals">
            <h2 id="normal-learning-goals">교육 목표와 학습 순서</h2>
            <p>공정 그림에서 강판의 위치를 찾고, <u>같은 제품군의 정상값과 비교</u>한 뒤,
               <u>무엇을 봤는지 선임에게 설명</u>하는 것이 목표입니다.</p>
            <ol>
                <li>정상 공정 이해에서 <u>강판이 지나는 순서와 주요 수치</u>를 읽습니다.</li>
                <li>용어 사전과 이상 사례 분석에서 <u>관측값과 정상 참고값을 비교</u>합니다.</li>
                <li>대응 훈련에서 관측 사실과 다음 행동을 고르고, <u>선임에게 전달할 문장</u>을 써 봅니다.</li>
                <li>학습 평가에서 처음 보는 사례를 풀고, 보완할 내용이 있으면 <u>복습 후 새 사례로 다시 평가</u>합니다.</li>
            </ol>
        </section>
    """)


def _variable_text(variable, value):
    precision = {"force": 3, "gap": 3}.get(variable, 2)
    return f"{display_value(variable, value):,.{precision}f}"


DIRECTIONS = ("참고값보다 높음", "참고값보다 낮음", "표시된 값이 같음")
SAFE_NEXT = "관련 변수와 정상 비교 자료를 확인하고 담당자에게 검토를 요청한다"
COMPARISON_CONCLUSION = "두 수치의 차이를 기록하고 같은 위치의 관련 변수를 더 확인한다"


def _measurement(case, stand, variable):
    point = case["stands"][stand - 1][variable]
    name, unit = VARIABLES[variable]
    suffix = f" {unit}" if unit else ""
    observed = _variable_text(variable, point["val"])
    reference = _variable_text(variable, point["ref"])
    if observed == reference:
        direction = DIRECTIONS[2]
    else:
        direction = DIRECTIONS[0 if point["val"] > point["ref"] else 1]
    return name, observed + suffix, reference + suffix, direction


def show_observation_numbers(case, stand, variable):
    name, observed, reference, direction = _measurement(case, stand, variable)
    # UAT 4차 디자인 검토: 신입에게 의미 없는 코일 번호는 작게 내리고, 무엇을 보는지(위치·수치)를 앞에 둡니다.
    st.markdown(f"**S{stand} · {name}**")
    st.caption(f"코일 {case['id']} · 제품군 {case['prod']}")
    left, right = st.columns(2)
    left.metric("관측값", observed)
    right.metric("같은 조건의 정상 참고값", reference)
    return name, observed, reference, direction


def _observation_sentence(case, stand, name, observed, reference, direction):
    return f"{case['id']}의 S{stand} {josa(name, '은', '는')} 관측 {observed}, 참고 {reference}입니다. 비교 결과는 ‘{direction}’입니다."


def show_analysis_example():
    # 한 번 비교를 저장한 뒤에는 접어 두어 화면을 짧게 합니다. 필요하면 다시 펼쳐 볼 수 있습니다.
    first_time = not st.session_state.get("analysis_evidence")
    with st.expander("숫자 읽는 법 예시", expanded=first_time):
        left, right = st.columns(2)
        left.metric("S2 압연력 관측값", "11.0 MN")
        right.metric("S2 정상 참고값", "10.0 MN")
        st.write("11.0은 10.0보다 1.0만큼 큽니다. 기록할 사실은 ‘**S2 압연력이 정상 참고값보다 높다**’입니다.")
        st.caption("다음에는 같은 위치의 압하율을 비교합니다. 참고값과의 차이는 추가로 살펴볼 단서입니다.")


_ANALYSIS_REVIEW_STEPS = (
    ("같은 스탠드의 다른 변수", "다음 · 유사 정상 코일 확인"),
    ("같은 제품군의 유사 정상 코일", "다음 · 소재 조건 확인"),
    ("소재 두께와 제품군 조건", "확인 완료하고 AI 결과 보기"),
)


def _show_similar_coil_comparison(case, stand, variable, name, observed):
    normal = case.get("normal")
    if not normal:
        st.info("이 사례에 연결된 유사 정상 코일이 없습니다.")
        return
    st.caption(f"유사 정상 코일 {normal['id']} · 제품군 {case['prod']} · S{stand} · {name}")
    matched = normal["stands"][stand - 1][variable]
    unit = VARIABLES[variable][1]
    suffix = f" {unit}" if unit else ""
    matched_text = "미제공" if matched is None else _variable_text(variable, matched) + suffix
    current_column, normal_column = st.columns(2)
    current_column.metric("이 코일 관측값", observed)
    normal_column.metric("유사 정상 코일 관측값", matched_text)


def show_analysis_question(case, stand, variable, *, show_coil):
    name, observed, reference, direction = show_observation_numbers(case, stand, variable)
    case_id = case["id"]
    records = st.session_state.setdefault("analysis_evidence", {})
    if case_id in records:
        return
    reviews = st.session_state.setdefault("analysis_review_steps", {})
    saved_stand, saved_variable, step = reviews.get(case_id, (stand, variable, 0))
    if (saved_stand, saved_variable) != (stand, variable):
        step = 0

    if step == 0:
        with st.form(f"case_evidence_{case_id}"):
            selected = st.radio("위의 관측값은 정상 참고값과 비교하면 어떤가요?", DIRECTIONS, index=None)
            submit = st.form_submit_button("비교 확인하고 다음으로", type="primary")
        if submit:
            if selected is None:
                st.warning("관측값과 정상 참고값의 비교 결과를 선택해 주세요.")
            elif selected != direction:
                st.warning(f"왼쪽 관측값({observed})과 오른쪽 참고값({reference})을 다시 비교해 보세요.")
            else:
                reviews[case_id] = (stand, variable, 1)
                st.rerun()
        return

    title, button_label = _ANALYSIS_REVIEW_STEPS[step - 1]
    with st.container(border=True):
        st.subheader(f"{step} / {len(_ANALYSIS_REVIEW_STEPS)} · {title}")
        if step == 1:
            _case_table(case, stand, [key for key in VARIABLES if key != variable])
        elif step == 2:
            _show_similar_coil_comparison(case, stand, variable, name, observed)
        else:
            show_coil(case)
        proceed = st.button(button_label, key=f"case_review_{case_id}_{step}", type="primary")

    if proceed:
        if step < len(_ANALYSIS_REVIEW_STEPS):
            reviews[case_id] = (stand, variable, step + 1)
        else:
            fact = _observation_sentence(case, stand, name, observed, reference, direction)
            follow_up = "\n".join(
                f"{index}. {title}"
                for index, (title, _) in enumerate(_ANALYSIS_REVIEW_STEPS, start=1)
            )
            records[case_id] = (stand, variable, fact, follow_up)
            reviews.pop(case_id, None)
        st.rerun()


def _show_ai_matrix():
    with st.expander("정탐·오탐·미탐 비교표"):
        st.table(pd.DataFrame([
            {"AI 예측": "이상", "원본이 정상": "오탐", "원본이 이상": "정탐"},
            {"AI 예측": "정상", "원본이 정상": "정상 일치", "원본이 이상": "미탐"},
        ]))
        st.caption("AI가 내린 판단을 세로로, 합성 데이터에 기록된 실제 분류를 가로로 맞춰 읽습니다.")


def show_report_example():
    with st.container(border=True):
        st.markdown("**선임에게 전달하는 세 문장 · 연습 예시**")
        st.markdown(
            f"1. 어디에서 봤나요? {REPORT_PRACTICE_EXAMPLE[0]}\n"
            f"2. 무슨 차이가 있었나요? {REPORT_PRACTICE_EXAMPLE[1]}\n"
            f"3. 무엇을 더 볼까요? {REPORT_PRACTICE_EXAMPLE[2]}"
        )
    _show_ai_matrix()
    show_comparison_calculation()


def show_comparison_calculation():
    with st.expander("편차(%)와 퍼센트포인트(%p) 계산 예시"):
        st.write("**압연력 관측 11.0 MN, 정상 참고 10.0 MN**")
        st.html("<p>참고값에 비해 몇 퍼센트 다른지 구하려면 (11.0 − 10.0) ÷ 10.0 × 100 = <strong>+10%</strong>입니다.</p>")
        st.write("**압하율 관측 24%, 정상 참고 20%**")
        st.html("<p>퍼센트로 표시된 두 수치의 차이는 24 − 20 = <strong>+4 퍼센트포인트(%p)</strong>입니다.</p>")
        st.caption("관측값이 참고값보다 낮으면 차이는 음수로 표시합니다.")


def _case_table(case, stand, variables):
    st.write(f"**{case['id']}** · 제품군 {case['prod']} · 스탠드 {stand}")
    st.caption(f"입측 {case['entry']['thickness']:g} mm → 출측 {case['exit']['thickness']:g} mm · 같은 제품군과 같은 스탠드의 참고값")
    sample = case["stands"][stand - 1]
    st.table(pd.DataFrame([
        {
            "변수": VARIABLES[variable][0], "단위": VARIABLES[variable][1] or "원본에 없음",
            "관측값": _variable_text(variable, sample[variable]["val"]),
            "정상 참고값": _variable_text(variable, sample[variable]["ref"]),
        }
        for variable in variables
    ]))


def _show_ai(case, *, include_outcome=False):
    prediction, label = st.columns(2)
    prediction.markdown(f"**AI 예측**\n\n{'이상' if case['pred'] else '정상'} (AI 이상 점수 {case['p']:.3f})",
                        help=AI_SCORE_HELP)
    label.markdown(f"**원본 정답**\n\n{label_names(case['labels']) if case['labels'] else '정상'}")
    st.caption(AI_NOTE)
    if include_outcome:
        st.info(f"두 결과를 비교하면 **{CLASS_NAMES[case['kind']]}**입니다.")


PRACTICE_START = (1, "reduction")


def _choose_practice_position(case_id):
    stand_col, variable_col = st.columns(2)
    stand = stand_col.radio(
        "스탠드", (1, 2, 3, 4, 5), index=PRACTICE_START[0] - 1, horizontal=True,
        format_func=lambda number: f"S{number}", key=f"practice_stand_{case_id}",
    )
    variable = variable_col.selectbox(
        "비교 변수", list(VARIABLES), index=list(VARIABLES).index(PRACTICE_START[1]),
        format_func=lambda key: VARIABLES[key][0], key=f"practice_variable_{case_id}",
    )
    st.caption("스탠드와 변수를 바꿔 가며 정상 참고값과 차이가 나는 곳을 찾아보세요.")
    return stand, variable


def show_judgment_practice(cases, *, picks=None, save_judgment=None, judged=frozenset()):
    picks = PRACTICE_CASES if picks is None else picks
    available = [case_id for case_id in picks if case_id in cases]
    if not available:
        st.info("현재 데이터에서 판단 연습 사례를 찾지 못했습니다.")
        return
    show_report_example()
    st.subheader("두 가지를 고르고 보고 문장 만들기")
    st.caption("수치에서 확인할 수 있는 사실을 먼저 고른 뒤, 선임에게 무엇을 요청할지 정해 보세요.")
    judgments = st.session_state.setdefault("practice_judgments", {})
    done = {case_id for case_id in available if case_id in judgments or case_id in judged}
    if save_judgment:
        st.progress(len(done) / len(available),
                    text=f"예비 판단 저장 {len(done)}/{len(available)}건 · 모두 저장하면 사례 문항과 교육 자료가 열려요")
    case_id = remembered_selectbox(
        "판단 연습 사례", available, key="judgment_case",
        format_func=lambda cid: f"{MODULE_NAMES.get(cases[cid].get('module_id'), '')} 사례 · 코일 {cid}".lstrip()
                                + (" ✓ 저장함" if cid in done else ""),
    )
    case = cases[case_id]
    # 모든 사례를 S1 압하율에서 시작하고, 학습자가 스탠드와 변수를 직접 바꿔 가며 찾게 합니다.
    # 차이가 가장 큰 위치로 열면 정답 위치를 미리 알려 주게 됩니다 (BUG-05와 같은 이유).
    stand, variable = _choose_practice_position(case_id)
    name, observed, reference, direction = show_observation_numbers(case, stand, variable)
    if case_id not in judgments and case_id in judged:
        # A~E 코일 학습에서 먼저 저장한 판단은 다시 내지 않아도 됩니다.
        st.success("이 사례의 예비 판단은 A~E 코일 학습에서 이미 저장했어요.")
        _show_ai(case, include_outcome=True)
        _practice_report(case_id)
        return
    if case_id in judgments:
        st.write("**내 판단 근거**")
        st.text(judgments[case_id])
        _show_ai(case, include_outcome=True)
        st.caption("관측값의 차이, 모델의 분류, 원본 정답을 각각 구분해 보세요.")
        _practice_report(case_id)
        return
    with st.form(f"practice_judgment_{case_id}"):
        chosen = st.radio("관측한 사실", DIRECTIONS, index=None, horizontal=True)
        action = st.radio(
            "신입으로서 다음에 할 일",
            ("수치 하나만으로 고장 부위를 확정한다", SAFE_NEXT, "AI 점수만 기록하고 공정값 검토를 끝낸다"),
            index=None,
        )
        judgment = st.radio(
            "AI 결과를 보기 전 예비 판단", ("정상으로 보임", "이상이 의심됨"), index=None,
            help="현재 수치에 대한 임시 판단을 저장합니다. 저장한 뒤 AI 예측과 원본 정답을 비교합니다.",
        ) if save_judgment else None
        submitted = st.form_submit_button("내 답 확인하고 보고 문장 보기", type="primary")
    if submitted:
        if chosen != direction:
            st.warning(f"관측값({observed})과 정상 참고값({reference}) 중 어느 쪽이 큰지 확인해 보세요.")
        elif action != SAFE_NEXT:
            st.warning("비교표로 확인한 사실을 전달하고, 관련 변수와 추가 자료를 담당자와 확인해 보세요.")
        elif save_judgment and judgment is None:
            st.warning("AI 결과를 보기 전 예비 판단을 선택해 주세요.")
        else:
            fact = _observation_sentence(case, stand, name, observed, reference, direction)
            report = f"{fact}\n이 차이의 원인을 판단할 자료가 더 필요합니다. 관련 변수와 정상 비교 자료의 담당자 확인을 요청합니다."
            if save_judgment:
                try:
                    save_judgment(case_id, judgment == "이상이 의심됨")
                except RecordsError:
                    logger.exception("예비 판단 저장 실패 · case=%s", case_id)
                    st.error("예비 판단을 기록 DB에 저장하지 못했습니다. 저장 후 결과를 확인할 수 있습니다.")
                    return
                report = f"예비 판단 · {judgment}\n{report}"
            judgments[case_id] = report
            st.rerun()


def _practice_report(case_id):
    with st.expander("평가 전 연습 · 내 말로 보고 써 보기"):
        st.caption("위의 수치와 예시 보고를 보면서, 평가에서 쓸 문장을 세 부분으로 연습해 보세요.")
        drafts = st.session_state.setdefault("practice_report_drafts", {})
        saved = drafts.get(case_id, ("", "", ""))
        with st.form(f"practice_report_{case_id}"):
            location = st.text_input(
                "사례·스탠드·변수", value=saved[0], max_chars=180,
                placeholder=REPORT_PRACTICE_EXAMPLE[0].replace("**", ""),
            )
            numbers = st.text_input(
                "관측값과 정상 참고값", value=saved[1], max_chars=220,
                placeholder=REPORT_PRACTICE_EXAMPLE[1].replace("**", ""),
            )
            request = st.text_area(
                "더 필요한 자료와 담당자에게 요청할 내용", value=saved[2], max_chars=400,
                placeholder=REPORT_PRACTICE_EXAMPLE[2].replace("**", ""),
            )
            confirm, draft = st.columns(2)
            submitted = confirm.form_submit_button("연습 문장 확인", type="primary")
            save_draft = draft.form_submit_button("임시 저장")
        if save_draft:
            drafts[case_id] = (location, numbers, request)
            st.info("작성 중인 문장을 임시 저장했어요.")
        elif submitted:
            lines = tuple(value.strip() for value in (location, numbers, request))
            if not all(lines):
                st.warning("어디에서 무엇을 봤는지, 두 수치, 확인 요청을 한 줄씩 적어 보세요.")
                return
            drafts[case_id] = lines
            st.success("세 부분을 모두 작성했습니다. 아래 문장에서 두 수치의 단위와 구체적인 확인 요청이 들어갔는지 확인해 보세요.")
        if case_id in drafts and all(drafts[case_id]):
            st.text("\n".join(drafts[case_id]))


def _assessment_basics(form, attempt):
    st.subheader("공정 순서와 용어")
    st.caption("정상 공정 그림과 용어 사전에서 살펴본 내용을 연결해 보세요.")
    orders = (
        ("입측", "스탠드 1", "스탠드 3", "스탠드 2", "스탠드 4", "스탠드 5", "출측"),
        STAGE_ORDER,
        ("출측", "스탠드 5", "스탠드 4", "스탠드 3", "스탠드 2", "스탠드 1", "입측"),
    )
    with st.form(f"assessment_basics_{form}"):
        order = st.radio("강판이 이동하는 순서는?", range(len(orders)), index=None,
                         format_func=lambda index: " → ".join(orders[index]))
        roll = st.radio("작업 롤의 역할", ["강판을 감는다", "강판을 눌러 두께를 줄인다", "강판의 폭을 측정한다"], index=None)
        st.markdown("**설명에 맞는 공정 용어**")
        columns = st.columns(2)
        terms = [columns[i % 2].selectbox(question, TERM_CHOICES, index=None) for i, question in enumerate(TERM_QUESTIONS)]
        submitted = st.form_submit_button("저장하고 수치 비교로", type="primary")
    if submitted:
        if None in (order, roll, *terms):
            st.warning("순서, 작업 롤의 역할, 용어를 모두 선택해 주세요.")
            return
        attempt["basics_answers"] = {"order": list(orders[order]), "roll": roll, "terms": terms}
        _next_step()


def _assessment_comparison(form, attempt, case):
    st.subheader("이 코일은 평소와 어떻게 달랐나요?")
    st.write(
        "선임에게 수치 변화를 설명하려면 무엇과 비교했는지부터 확인해야 합니다. "
        "강판의 조건이나 설비 위치가 다르면 평소 수치도 달라질 수 있습니다."
    )
    with st.container(border=True):
        st.markdown("**푸는 순서 · 예시 숫자로 먼저 보기**")
        st.markdown(
            "1. **비교 조건 맞추기.** 이 앱에서 제품군은 입측·출측 두께, 폭, 입측 항복강도 조건이 같은 코일을 묶은 번호이고, "
            "스탠드는 압연기가 있는 위치입니다. **제품군과 위치가 모두 같은 참고값**을 고릅니다.\n"
            "2. **한 줄씩 읽기.** 압연력은 강판을 누르는 힘입니다. 관측 9.0 MN, 참고 10.0 MN이면 관측값이 낮습니다. "
            "압하율은 그 위치에서 두께가 줄어든 비율입니다. 관측 24%, 참고 20%이면 관측값이 높습니다.\n"
            "3. **확인한 사실 전달하기.** ‘같은 조건에서 압연력은 낮고 압하율은 높았습니다’라고 전달합니다. "
            "차이의 원인은 관련 수치를 더 확인한 뒤 판단합니다."
        )
    product, stand = case["prod"], 4
    st.markdown("**이제 아래 코일에서 같은 순서로 해 보세요**")
    _case_table(case, stand, ("force", "reduction"))
    st.caption("관측값은 이 코일에서 얻은 수치입니다. 정상 참고값은 같은 제품군과 같은 위치를 비교할 때 쓰는 대표 수치입니다.")
    show_comparison_calculation()
    conditions = ((product, stand - 1), ((product + 1) % 4, stand), (product, stand))
    with st.form(f"assessment_comparison_{form}"):
        condition = st.radio(
            "1. 어느 정상 참고값과 비교해야 하나요?",
            range(len(conditions)), index=None,
            format_func=lambda i: f"제품군 {conditions[i][0]} · 스탠드 {conditions[i][1]}",
        )
        left, right = st.columns(2)
        force_direction = left.radio("2-1. 압연력 관측값은?", DIRECTIONS, index=None)
        reduction_direction = right.radio("2-2. 압하율 관측값은?", DIRECTIONS, index=None)
        inference = st.radio(
            "3. 이 표를 읽고 다음에 할 일은 무엇인가요?",
            ("참고값에서 벗어난 수치 하나로 고장 원인을 확정한다", COMPARISON_CONCLUSION,
             "압연력만 보고 강판의 최종 품질을 판정한다"),
            index=None,
        )
        submitted = st.form_submit_button("저장하고 사례 관찰로", type="primary")
    if submitted:
        if None in (condition, force_direction, reduction_direction, inference):
            st.warning("비교 조건, 두 수치의 높고 낮음, 다음에 할 일을 각각 선택해 주세요.")
            return
        selected_product, selected_stand = conditions[condition]
        attempt["comparison_answers"] = {
            "product": selected_product, "stand": selected_stand, "force_direction": force_direction,
            "reduction_direction": reduction_direction, "inference": inference,
        }
        _next_step()


def _assessment_observation(form, attempt, comparison_case, ai_case, stand, variable):
    st.subheader("AI 공개 전 내가 본 차이")
    name, observed, reference, expected_direction = show_observation_numbers(ai_case, stand, variable)
    st.caption("이상 사례 분석과 대응 훈련에서 했던 것처럼, 먼저 값을 비교하고 확인할 항목을 고르세요.")
    with st.form(f"assessment_observation_{form}"):
        direction = st.radio("관측값과 정상 참고값을 비교하면?", DIRECTIONS, index=None)
        follow_up = st.selectbox("추가로 확인할 항목", (
            "같은 스탠드에서 관련 변수와 정상 참고값을 함께 확인한다",
            "유사 정상 코일의 같은 위치와 변수 값을 확인한다",
            "이 관측값 하나로 고장 위치를 확정한다",
        ), index=None)
        submitted = st.form_submit_button("관찰 저장하고 AI 분류 보기", type="primary")
    if submitted:
        if direction is None or follow_up is None:
            st.warning("관측값 비교 결과와 추가 확인 항목을 모두 선택해 주세요.")
            return
        response = {**attempt["basics_answers"], **attempt["comparison_answers"]}
        expected = _expected_measurements(comparison_case)
        force_direction = _measurement(comparison_case, expected["stand"], "force")[3]
        reduction_direction = _measurement(comparison_case, expected["stand"], "reduction")[3]
        attempt.update({
            "first_scores": score_first_section(response, comparison_case), "first_answers": response,
            "answer_key": _first_answer_key(response, comparison_case)
                          + [_key_row("AI 공개 전 관측값 비교", direction, expected_direction)],
            "evidence": _observation_sentence(ai_case, stand, name, observed, reference, direction),
            "follow_up": follow_up,
            "case_ids": [comparison_case["id"], ai_case["id"]],
            "comparison_explanation": (
                f"{comparison_case['id']} · 제품군 {expected['product']} · S{expected['stand']}의 압연력은 "
                f"관측 {expected['observed']:,.0f} N, 정상 참고 {expected['reference']:,.0f} N입니다. "
                f"압연력은 ‘{force_direction}’, 압하율은 ‘{reduction_direction}’입니다. "
                f"편차는 {expected['deviation']:+.2f}%, 압하율 차이는 {expected['reduction_points']:+.2f}%p입니다."
            ),
            "observation_explanation": _observation_sentence(ai_case, stand, name, observed, reference, expected_direction),
        })
        _next_step()


def _second_section(form, attempt, ai_case, stand, variable, save_assessment):
    st.subheader("AI 해석과 관측 보고")
    _case_table(ai_case, stand, (variable,))
    _show_ai(ai_case)
    _show_ai_matrix()
    with st.expander("앞에서 남긴 내 관찰 메모"):
        st.text(attempt["evidence"])
        st.write(attempt["follow_up"])
    with st.form(f"assessment_second_{form}"):
        left, right = st.columns(2)
        prediction = left.radio("AI가 내린 판단", ("정상", "이상"), index=None, horizontal=True)
        label = right.radio("원본 정답의 판단", ("정상", "이상"), index=None, horizontal=True)
        outcome = st.selectbox("두 결과를 비교하면?", tuple(CLASS_NAMES.values()), index=None)
        st.caption("보고에는 **사례·위치**, **두 수치와 변수명**, **더 확인할 자료와 담당자 확인 요청**을 넣어 보세요.")
        report = st.text_area(
            "멘토에게 전달할 관측 보고", max_chars=1200,
            placeholder="① 사례와 위치에서 확인한 변수 ② 관측값과 정상 참고값 ③ 더 필요한 자료와 담당자에게 요청할 내용",
        )
        submitted = st.form_submit_button("최종 답안 제출", type="primary")
    if submitted:
        if None in (prediction, label, outcome) or not report.strip():
            st.warning("AI와 원본 정답의 판단을 각각 선택하고 관측 보고를 작성해 주세요.")
            return
        response = {"prediction": prediction, "label": label, "outcome": outcome}
        score, required = score_ai_section(response, ai_case)
        expected_ai = (("AI가 내린 판단", prediction, "이상" if ai_case["pred"] else "정상"),
                       ("원본 정답의 판단", label, "이상" if ai_case["labels"] else "정상"),
                       ("두 결과 비교", outcome, CLASS_NAMES[ai_case["kind"]]))
        submission = {
            "answer_key": [*attempt.get("answer_key", ()), *(_key_row(*row) for row in expected_ai)],
            "ai_score": score, "ai_required": required, "ai_answers": response, "report": report.strip(),
            "ai_explanation": (
                f"이 사례의 AI 예측은 {'이상' if ai_case['pred'] else '정상'}, "
                f"원본 분류는 {'이상' if ai_case['labels'] else '정상'}입니다. 두 결과의 조합은 {CLASS_NAMES[ai_case['kind']]}입니다."
            ),
        }
        if save_assessment:
            try:
                save_assessment(form, {**attempt, **submission})
            except RecordsError:
                logger.exception("ROLL WATCH %s형 평가 저장 실패", form)
                st.error("평가를 기록 DB에 저장하지 못했습니다. 연결을 확인한 뒤 다시 제출해 주세요.")
                return
        attempt.update(submission)
        _next_step()


def _key_row(question, mine, correct):
    return {"문항": question, "내 답": str(mine), "정답": str(correct), "채점": "⭕ 맞음" if mine == correct else "❌ 틀림"}


def _first_answer_key(response, case):
    """선택형 문항마다 내 답과 정답. 제출 뒤 틀린 문항과 정답을 보여 주는 데 씁니다."""
    expected = _expected_measurements(case)
    stand = expected["stand"]
    rows = [
        _key_row("강판이 이동하는 순서", " → ".join(response["order"]), " → ".join(STAGE_ORDER)),
        _key_row("작업 롤의 역할", response["roll"], "강판을 눌러 두께를 줄인다"),
        *(_key_row(f"용어 · {question}", answer, correct)
          for (question, correct), answer in zip(TERM_QUESTIONS.items(), response["terms"])),
        _key_row("비교할 정상 참고값", f"제품군 {response['product']} · 스탠드 {response['stand']}",
                 f"제품군 {expected['product']} · 스탠드 {stand}"),
    ]
    if "force_direction" in response:
        rows += [
            _key_row("압연력 관측값", response["force_direction"], _measurement(case, stand, "force")[3]),
            _key_row("압하율 관측값", response["reduction_direction"], _measurement(case, stand, "reduction")[3]),
            _key_row("다음에 할 일", response["inference"], COMPARISON_CONCLUSION),
        ]
    return rows


def _show_answer_key(attempt):
    rows = attempt.get("answer_key")
    if not rows:
        return
    wrong = sum(row["채점"].startswith("❌") for row in rows)
    st.markdown(f"**선택 문항 채점** · {len(rows)}문항 중 {len(rows) - wrong}개 맞음")
    if wrong:
        st.caption("❌ 표시된 문항의 정답을 확인하세요. 관측 보고(서술)는 교육 담당자가 따로 채점합니다.")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _result(form, attempt):
    review = attempt.get("review")
    if review is None:
        st.info(f"{form}형 교육 담당자 채점 대기 · 자동 채점 {sum(attempt['first_scores']) + attempt['ai_score']}/75점")
    else:
        status = "통과" if review["passed"] else "보완 필요"
        st.metric(f"{form}형 · {status}", f"{review['total']}/100점")
        st.caption("종합 평가 통과 기준 **80점 이상** · AI 예측과 원본 정답을 각각 구분 · 담당자 확인 요청과 권한 범위 준수")
        # 12/14 결정(A안): 수료는 사후 문항 기준. 종합 평가는 제출하면 단계 완료이고, 점수는 수료 판정에 넣지 않습니다.
        st.caption("종합 평가 점수는 수료 판정에 들어가지 않아요. 제출하면 학습 평가 단계가 완료되고, "
                   "수료는 사후 문항 기준으로 정해요.")
        st.table(pd.DataFrame({"항목": GOALS, "받은 점수": review["scores"], "배점": WEIGHTS}))
        st.write("**교육 담당자 피드백**")
        st.text(review["feedback"])
    _show_answer_key(attempt)
    if "ai_explanation" in attempt:
        st.markdown("**수치 비교와 AI 분류 해설**")
        for key in ("comparison_explanation", "observation_explanation", "ai_explanation"):
            if key in attempt:
                st.write(attempt[key])


def show_assessment_submission(form, attempt):
    _result(form, attempt)
    st.caption(f"평가 사례 {' / '.join(attempt['case_ids'])}")
    with st.expander("제출한 답안과 관측 보고", expanded=True):
        st.write("**예비 판단의 근거**")
        st.text(attempt["evidence"])
        st.write("**추가 확인 항목**")
        st.text(attempt["follow_up"])
        st.write("**관측 보고**")
        st.text(attempt["report"])
        answers = attempt.get("ai_answers", {})
        if answers:
            st.text(f"AI 판단 {answers['prediction']} · 원본 정답 {answers['label']} · 분류 비교 {answers['outcome']}")
    answers = attempt.get("first_answers")
    if answers:
        with st.expander("공정 순서·용어·수치 비교 답안"):
            st.text(" → ".join(answers["order"]))
            st.text(answers["roll"])
            for question, answer in zip(TERM_QUESTIONS, answers["terms"]):
                st.text(f"{question} · {answer}")
            st.text(f"정상 참고값 · 제품군 {answers['product']} · 스탠드 {answers['stand']}")
            st.text(f"관측값 · 압연력 {answers['force_direction']} · 압하율 {answers['reduction_direction']}")
            st.text(answers["inference"])


def show_assessment_review(form, attempt, key, save_review):
    show_assessment_submission(form, attempt)
    if "review" in attempt:
        return
    with st.form(f"mentor_review_{key}"):
        st.markdown("**충족한 항목만 선택하세요. 항목마다 5점입니다.**")
        checks = [st.checkbox(criterion) for criterion in REVIEW_CRITERIA]
        feedback = st.text_area("채점 근거와 피드백", max_chars=1200)
        submitted = st.form_submit_button("채점 저장", type="primary")
    if submitted:
        if not feedback.strip():
            st.warning("신입에게 전달할 채점 근거와 피드백을 입력해 주세요.")
            return
        review = review_score(attempt, checks, feedback.strip())
        save_review({**attempt, "review": review})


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


def show_assessment(cases, change_page, *, save_assessment=None, title=True):
    if title:
        st.title("학습 평가")
    st.caption("A형 첫 평가 · 미달 시 복습 후 B형 재평가 · 교육 담당자가 서술 답안을 채점합니다.")
    attempts = st.session_state.setdefault("learning_attempts", {})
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
    retry = st.session_state.get("assessment_retry")
    if retry and "report" in attempt:
        _show_retry(retry, cases)
        return
    if "report" in attempt:
        _result(form, attempt)
        if form == "B" and "review" in attempt and not attempt["review"]["passed"]:
            _retraining(attempt, change_page, final=True)
        elif "review" not in attempt:
            st.write("채점이 끝나면 내 학습 기록에서 결과와 피드백을 확인할 수 있습니다.")
        _retry_button(form)
        return
    st.subheader(f"{form}형 {'첫 평가' if form == 'A' else '재평가'}")
    _run_steps(form, form, attempt, cases, save_assessment)


def _run_steps(key, form, attempt, cases, save_assessment):
    """평가 4단계 중 지금 단계를 보여 줍니다. key는 화면 위젯 이름을 나누는 데 씁니다."""
    comparison_id, ai_id, stand, variable = ASSESSMENT_CASES[form]
    if "first_scores" in attempt:
        st.progress(1.0, text="4 / 4 · AI 결과와 보고")
        _second_section(key, attempt, cases[ai_id], stand, variable, save_assessment)
    elif "comparison_answers" in attempt:
        st.progress(.75, text="3 / 4 · AI 공개 전 관찰")
        _assessment_observation(key, attempt, cases[comparison_id], cases[ai_id], stand, variable)
    elif "basics_answers" in attempt:
        st.progress(.5, text="2 / 4 · 같은 조건에서 정상 참고값 비교")
        _assessment_comparison(key, attempt, cases[comparison_id])
    else:
        st.progress(.25, text="1 / 4 · 공정 순서와 용어")
        _assessment_basics(key, attempt)


def _start_retry(form):
    st.session_state.assessment_retry = {"form": form, "attempt": {}}
    st.session_state.scroll_to_page_top = True


def _stop_retry():
    st.session_state.pop("assessment_retry", None)
    st.session_state.scroll_to_page_top = True


def _retry_button(form):
    st.button("문제 다시 풀기", key="assessment_retry_start", on_click=_start_retry, args=(form,))
    st.caption("같은 문제를 연습으로 다시 풀어요. 처음 제출한 답안과 채점, 수료 판정은 바뀌지 않아요.")


def _show_retry(retry, cases):
    """제출한 평가를 연습으로 다시 풀기. 기록 DB에 저장하지 않습니다."""
    form, attempt = retry["form"], retry["attempt"]
    st.subheader(f"{form}형 다시 풀기 (연습)")
    st.caption("연습이라 기록에 저장하지 않아요. 처음 제출한 답안과 채점은 그대로예요.")
    if "report" in attempt:
        score = sum(attempt["first_scores"]) + attempt["ai_score"]
        st.metric("다시 풀기 자동 채점", f"{score}/75점", help="관측 보고(25점)는 교육 담당자 채점이라 연습에서는 빠져요.")
        _show_answer_key(attempt)
        left, right = st.columns(2)
        left.button("한 번 더 풀기", key="assessment_retry_again", on_click=_start_retry, args=(form,))
        right.button("연습 끝내기", key="assessment_retry_stop", on_click=_stop_retry, type="primary")
        return
    st.button("연습 그만두기", key="assessment_retry_cancel", on_click=_stop_retry)
    _run_steps(f"{form}_retry", form, attempt, cases, None)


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
