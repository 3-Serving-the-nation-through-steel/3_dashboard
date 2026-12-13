"""사례 화면: 이상 사례 분석, 대응 훈련."""
from uuid import uuid4

import streamlit as st

from coil_views import graph, show_coil, stand_table
from course import MENU_ASSESSMENT, MENU_TRAINING
from data_utils import AI_NOTE, AI_SCORE_HELP, CLASS_NAMES, VARIABLES, focus_observation, label_names
from app_logging import get_logger
from glossary import VARIABLE_GUIDE
from learner_text import material_body, material_title, plain
from learning import (
    show_analysis_example, show_analysis_question, show_judgment_practice, show_observation_numbers,
)
from mill_viewer import show_mill_viewer
from records_db import RecordsError
from study_session import remembered_selectbox, save_progress

logger = get_logger("screens_cases")


def show_analysis(course):
    data, analysis_cases = course.data, course.analysis_cases
    st.title("이상 사례 분석")
    st.write("예시에서 숫자 읽는 법을 본 뒤, 새 코일에서 같은 방법으로 두 값을 비교해 보세요.")
    show_analysis_example()
    st.subheader("새 코일에서 두 값 비교하기")
    if not analysis_cases:
        st.info("정상 기준과 비교할 분석 사례가 없습니다.")
        course.next_lesson(MENU_TRAINING)
        return
    with st.expander("제품군으로 사례 좁히기"):
        products = sorted({item["prod"] for item in analysis_cases.values()})
        product = remembered_selectbox("제품군 필터", ["전체", *products], key="analysis_product")
    options = [key for key, item in analysis_cases.items() if product == "전체" or item["prod"] == product]
    case = analysis_cases[remembered_selectbox("코일 사례", options, key="analysis_id",
                                               format_func=lambda cid: f"코일 {options.index(cid) + 1} · {cid}")]
    course.record_visit(case["id"], "A", "B")
    focus_stand, focus_var, deviation = focus_observation(case, data["normal_p95"])
    # UAT 4차 디자인 검토: 3D 그림을 지나야 비교 문제가 나와서, 문제를 먼저 두고 3D는 켜야 보이게 합니다.
    show_analysis_question(case, focus_stand, focus_var, show_coil=show_coil)
    if st.toggle("3D 그림에서 이 위치 보기", key="analysis_show_3d"):
        show_mill_viewer(case, focus_stand, focus_var)
    evidence = st.session_state.analysis_evidence.get(case["id"])
    if evidence is not None:
        course.record_visit(case["id"], "C")
        stand, observed_var, memo, follow_up = evidence
        st.caption(f"저장한 위치 · S{stand} · {VARIABLES[observed_var][0]}")
        st.markdown("**비교한 사실**")
        st.text(memo)
        st.markdown("**추가 확인 항목**")
        st.text(follow_up)
        st.subheader("AI 분류와 원본 정답 비교")
        prediction, label = st.columns(2)
        with prediction:
            threshold = case.get("threshold", data["threshold"])
            precision = 3 if case.get("eval_scheme") == "B" else 4
            # 원본 판정 기준값은 화면에 한 번만 보이도록 도움말로 옮깁니다.
            st.metric("AI 이상 점수", f"{case['p']:.3f}",
                      help=f"{AI_SCORE_HELP} 이 사례의 판정 기준값은 {threshold:.6f}이에요.")
            st.caption(f"{'이상 경보' if case['pred'] else '정상 분류'} · 판정 기준값 {threshold:.{precision}f}")
        with label:
            st.metric("분류 결과 비교", CLASS_NAMES[case["kind"]])
            st.markdown(f"원본 정답 · {label_names(case['labels'])}",
                     help="합성 데이터를 만들 때 기록해 둔 실제 이상 여부예요. AI 예측이 맞았는지 볼 때 기준이 돼요.")
        st.info(f"이 사례에서 먼저 살펴본 S{focus_stand} {VARIABLES[focus_var][0]}의 참고값 대비 편차는 "
                f"{deviation:+.1f}%입니다. 원인을 판단하려면 관련 변수와 정상 비교 자료를 함께 확인합니다.")
        st.caption("AI 점수는 **사전에 계산한 값**입니다. " + AI_NOTE)
    with st.expander("코일 정보, 다른 스탠드 수치와 그래프 보기"):
        show_coil(case)
        st.caption(f"유사 정상 코일 · {case['normal']['id']}" if case.get("normal") else "유사 정상 코일 미제공")
        selected_stand = st.radio("스탠드", range(1, 6), index=focus_stand - 1, horizontal=True,
                                  format_func=lambda x: f"S{x}", key=f"analysis_stand_{case['id']}")
        variable = st.selectbox("비교 변수", list(VARIABLES), index=list(VARIABLES).index(focus_var),
                                format_func=lambda x: VARIABLES[x][0], key=f"analysis_var_{case['id']}")
        stand_table(case, selected_stand)
        graph(case, variable, selected_stand, data["normal_p95"])
    course.next_lesson(MENU_TRAINING, emphasis=False)


@st.dialog("신입사원 대응 가이드", width="large")
def training_dialog(course, case_id):
    case = course.cases[case_id]
    focus_stand, focus_var, deviation = focus_observation(case, course.data["normal_p95"])
    show_observation_numbers(case, focus_stand, focus_var)
    st.caption(VARIABLE_GUIDE[focus_var][0])
    st.info(f"제품군 정상 참고값 대비 {deviation:+.1f}% (고장 원인 확정 아님)")
    st.markdown("**01. 소재 조건과 관측 위치 파악**")
    st.write(f"입측 {case['entry']['thickness']} mm · 출측 {case['exit']['thickness']} mm")
    st.markdown("**02. 정상 참고값과 비교**")
    st.write("다른 공정 변수도 확인해 관측 근거를 모아 보세요.")
    with st.form(f"training_form_{case_id}"):
        check1 = st.checkbox("소재 조건과 스탠드를 확인했습니다.")
        check2 = st.checkbox("관측값과 정상 참고값을 비교했습니다.")
        check3 = st.checkbox("관련 변수도 확인하고 원인을 단정하지 않았습니다.")
        st.markdown("**03. 판단 및 보고 연습**")
        judgment = st.selectbox("추가 확인 요청", ["이상 의심 · 담당자 확인 필요", "운전 조건 재확인 필요", "판단 보류"])
        memo = st.text_area("관측 근거 및 요청 내용",
                            placeholder="S__에서 __을 확인했습니다. 관측 __, 정상 참고 __입니다. 담당자에게 __ 확인을 요청합니다.")
        submit = st.form_submit_button("교육용 기록 저장", type="primary")
    if submit:
        if not (check1 and check2 and check3 and memo.strip()):
            st.error("세 가지 확인 항목과 보고 근거를 모두 작성해 주세요.")
        else:
            st.session_state.reports[case_id] = {
                "judgment": judgment, "memo": memo.strip(), "reviewed": False, "submission_id": uuid4().hex,
            }
            if save_progress(course.records):
                st.rerun()
    st.caption("실제 담당자에게 전송되지 않습니다. 임의 조작이나 재가동 판단은 하지 않습니다.")


def show_db_materials(course):
    materials = course.data["materials"]
    if not materials:
        st.caption("DB 교육 콘텐츠는 검토 통과 후 공개됩니다.")
        return
    if not course.db_course_ready():
        course.lock_notice(course.practice_notice("검토된 교육 자료가 열립니다.")
                           + " 전동기 자료에는 판단 연습 사례의 해설이 들어 있습니다.")
        return
    st.subheader("검토된 교육 자료")
    for item in materials:
        with st.expander(material_title(item)):
            st.caption(f"v{item['version']} · 팀 내부 교육 검토 통과 · 현장 승인 {item['site_approval']}")
            st.markdown(material_body(item["body_md"]))
            if item["source_ref"]:
                st.caption(f"자료에 기록된 출처 · {plain(item['source_ref'])}")


def show_training(course):
    cases, analysis_cases, local_study = course.cases, course.analysis_cases, course.local_study
    st.title("대응 훈련")
    # UAT 3차: 사례 문항은 판단 연습 4건(전동기, 베어링, 작업 롤, 압하율)을 모두 저장해야 열리는데,
    # 여기에는 전동기 1건만 보여서 선택 학습(A~E)을 하지 않으면 끝낼 수 없었습니다. 4건을 모두 보여 줍니다.
    picks = course.data.get("guided_cases")
    practice = {**course.practice_cases,
                **{case_id: cases[case_id] for case_id in (picks or ()) if case_id in cases}}
    judged = set()
    if local_study:
        try:
            judged = local_study.judged_case_ids()
        except RecordsError:
            logger.exception("예비 판단 목록 조회 실패")
    show_judgment_practice(
        practice, picks=picks, judged=judged,
        save_judgment=local_study.save_judgment if local_study else None,
    )
    if local_study:
        show_db_materials(course)
    course.next_lesson(MENU_ASSESSMENT, emphasis=False)
    if not analysis_cases:
        return
    with st.expander("다른 코일로 관측 보고 연습"):
        case_id = remembered_selectbox("훈련할 코일", list(analysis_cases), key="training_id")
        if st.button("단계별 대응 가이드 열기"):
            training_dialog(course, case_id)
        if case_id in st.session_state.reports:
            report = st.session_state.reports[case_id]
            st.success("교육용 인계 기록이 작성되었습니다.")
            st.write("AI 예측:", "이상" if cases[case_id]["pred"] else "정상")
            st.caption(AI_NOTE)
            st.write("원본 정답:", label_names(cases[case_id]["labels"]))
            st.write("작성한 판단:", report["judgment"])
            st.text(report["memo"])
            st.download_button("인계 기록 다운로드", f"{case_id}\n{report['judgment']}\n{report['memo']}",
                               file_name="training_report.txt")
