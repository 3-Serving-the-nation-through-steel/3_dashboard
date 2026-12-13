"""평가 화면: 학습 평가(사후 문항 → 사례 문항 → 종합 평가), 학습 결과."""
import streamlit as st

from course import MENU_RESULTS, MENU_TRAINING
from course_quiz import complete as course_quiz_complete, show_completion, show_course_quiz
from data_utils import normal_progress
from learning import show_assessment, show_assessment_results
from records_db import RecordsError, report_submission_id
from study_session import continue_from_records, refresh_assessments
from app_logging import get_logger

logger = get_logger("screens_assessment")

ASSESSMENT_STEP_KEY = "assessment_step"


def show_db_quiz(course, kind):
    items = [item for item in course.data["approved_quiz"] if item["quiz_kind"] == kind]
    if not items:
        return False
    local_study = course.local_study
    with st.expander(f"{kind} 문항 · {len(items)}개", expanded=kind != "사전"):
        try:
            saved = local_study.quiz_answers()
        except RecordsError:
            logger.exception("%s 문항 제출 답안 조회 실패", kind)
            st.error("기록 DB에서 제출된 답안을 읽지 못했습니다.")
            return False
        if all(item["quiz_id"] in saved for item in items):
            if kind == "사전":
                st.success(f"사전 응답 {len(items)}개를 저장했습니다.")
            else:
                score = sum(saved[item["quiz_id"]] for item in items)
                st.success(f"{kind} 문항 {len(items)}개 저장 완료 · {score}/{len(items)}개 정답")
                for item in items:
                    st.write(f"**{item['question']}**")
                    st.write(f"정답 · {item['options'][item['answer_index']]}")
                    st.caption(item["explanation"])
            return True
        if kind == "사전":
            st.caption("학습을 시작하기 전에 답해 보세요. 사전 응답은 평가 점수에 포함되지 않습니다.")
        with st.form(f"db_course_quiz_{kind}"):
            choices = []
            for index, item in enumerate(items, 1):
                if item["case_id"]:
                    st.caption(f"연결 사례 · {item['case_id']}")
                choices.append(st.radio(
                    f"{index}. {item['question']}", range(len(item["options"])), index=None,
                    format_func=item["options"].__getitem__, key=f"db_quiz_{item['quiz_id']}",
                ))
            submitted = st.form_submit_button(f"{kind} 문항 제출", type="primary")
        if submitted:
            if None in choices:
                st.warning("모든 문항에 답한 뒤 제출해 주세요.")
            else:
                try:
                    local_study.save_quiz(items, choices)
                except RecordsError:
                    logger.exception("%s 문항 답안 저장 실패 · 문항 %d개", kind, len(items))
                    st.error("답안을 기록 DB에 저장하지 못했습니다.")
                else:
                    if kind == "사후":
                        st.session_state.db_course_complete = True
                    st.rerun()
    return False


def show_assessment_flow(course):
    """사후 문항 → 사례 문항 → 종합 평가를 한 흐름으로 보여 줍니다."""
    st.title("학습 평가")
    case_items = [item for item in course.data["approved_quiz"] if item["quiz_kind"] == "사례"]
    try:
        saved_answers = course.local_study.quiz_answers() if case_items else {}
    except RecordsError:
        logger.exception("학습 평가 화면의 사례 문항 답안 조회 실패")
        saved_answers = {}
        st.warning("기록 DB에서 사례 문항 답안을 읽지 못했습니다.")
    attempts = st.session_state.get("learning_attempts", {})
    steps = {}
    if course.post_items:
        steps["사후 문항"] = course_quiz_complete(course.post_items, course.course_responses)
    if case_items:
        steps["사례 문항"] = all(item["quiz_id"] in saved_answers for item in case_items)
    steps["종합 평가 (A·B형)"] = any("report" in attempt for attempt in attempts.values())
    names = list(steps)

    # 처음 열면 아직 끝나지 않은 첫 단계를 보여 줍니다.
    if st.session_state.get(ASSESSMENT_STEP_KEY) not in names:
        st.session_state[ASSESSMENT_STEP_KEY] = next((name for name in names if not steps[name]), names[-1])
    done = sum(steps.values())
    st.progress(done / len(names), text=f"평가 {done}/{len(names)}단계 완료 · 순서대로 진행해 주세요")
    current = st.segmented_control(
        "평가 단계", names, key=ASSESSMENT_STEP_KEY, label_visibility="collapsed",
        format_func=lambda name: f"{names.index(name) + 1}. {name}{' ✓' if steps[name] else ''}",
    ) or names[0]

    if current == "사후 문항":
        show_course_quiz("사후", course.post_items, course.course_responses, course.records,
                         pre_items=course.pre_items)
    elif current == "사례 문항":
        st.subheader("사례 문항")
        st.caption("대응 훈련에서 살펴본 사례와 검토된 교육 자료를 바탕으로 답합니다.")
        st.button("검토된 교육 자료 다시 보기", on_click=course.change_page, args=(MENU_TRAINING,))
        if not course.db_course_ready():
            st.info(course.practice_notice("사례 문항이 열립니다."))
        else:
            show_db_quiz(course, "사례")
    else:
        show_assessment(course.cases, course.change_page, save_assessment=course.local_study.save_assessment,
                        title=False)

    index = names.index(current)
    if steps[current] and index + 1 < len(names):
        def go_next():
            st.session_state[ASSESSMENT_STEP_KEY] = names[index + 1]
            st.session_state.scroll_to_page_top = True

        st.button(f"다음 평가 · {names[index + 1]}", type="primary", on_click=go_next)


def show_assessment_page(course):
    refresh_assessments(course.records)
    if course.local_study and course.data["approved_quiz"]:
        show_assessment_flow(course)
    else:
        show_assessment(course.cases, course.change_page, save_assessment=course.records.save_assessment)
    course.next_lesson(MENU_RESULTS)


def show_results(course):
    records, local_study, data = course.records, course.local_study, course.data
    st.title("학습 결과")
    show_completion(course.post_items, course.course_responses)
    refresh_assessments(records)
    if st.session_state.study_view_records:
        st.caption(f"이어서 학습할 화면 · {st.session_state.learn_page}")
        continue_from_records(records)
    completed = sum(normal_progress(p["stands"], p["variables"]) == (5, 6)
                    for p in st.session_state.learn.values())
    reports = st.session_state.reports
    try:
        reviews = records.report_reviews() if reports else {}
    except RecordsError:
        logger.exception("인계 보고 피드백 조회 실패 · 보고 %d건", len(reports))
        reviews = None
        st.warning("인계 보고의 교육 담당자 피드백을 불러오지 못했습니다.")
    feedback = {case_id: (reviews or {}).get((case_id, report_submission_id(report)))
                for case_id, report in reports.items()}
    reviewed = {case_id for case_id, report in reports.items()
                if report.get("reviewed") or feedback[case_id] is not None}
    if local_study:
        try:
            # 이 화면이 쓰는 기록 다섯 가지를 DB 한 번 왕복으로 읽습니다.
            local_study.prefetch("judged", "counts", "quiz", "history")
        except RecordsError:
            logger.exception("학습 결과 기록 미리 읽기 실패")
    practice = course.practice_progress() if local_study else None

    # 숫자만 늘어놓지 않고, 0건이면 무엇을 하면 채워지는지 바로 아래에 알려 줍니다.
    st.subheader("학습 활동")
    columns = st.columns(4)
    with columns[0]:
        st.metric("정상 공정 탐색", f"{completed}건",
                  help="정상 공정 이해에서 한 코일로 S1~S5와 수치 6개를 모두 확인한 코일 수입니다.")
        if not completed:
            st.caption("정상 공정 이해에서 S1~S5와 수치 6개를 모두 확인하면 1건이 돼요.")
    with columns[1]:
        if practice is None:
            st.metric("판단 연습", "—")
        else:
            done, total = practice
            st.metric("판단 연습", f"{done}/{total}건")
            if done < total:
                st.caption("대응 훈련이나 A~E 코일 학습에서 예비 판단을 저장하면 채워져요.")
    with columns[2]:
        st.metric("인계 보고 작성", f"{len(reports)}건")
        if not reports:
            st.caption("대응 훈련에서 인계 보고를 제출하면 채워져요.")
    with columns[3]:
        st.metric("담당자 검토 완료", "—" if reviews is None else f"{len(reviewed)}건")
        if reports and not reviewed and reviews is not None:
            st.caption("교육 담당자가 검토하면 피드백이 아래에 보여요.")
    for case_id, report in reports.items():
        status = "검토 완료" if case_id in reviewed else "검토 대기"
        with st.expander(f"인계 보고 {case_id} · {status}"):
            st.write(report["judgment"])
            st.text(report["memo"])
            if feedback[case_id] is not None:
                st.markdown("**교육 담당자 피드백**")
                st.text(feedback[case_id])
    show_assessment_results()
    if local_study:
        try:
            _, assessments = local_study.saved_counts()
            quiz_answers = local_study.quiz_answers()
            history = local_study.journey_history()
        except RecordsError:
            logger.exception("학습 결과 화면의 저장 건수 조회 실패")
            st.warning("기록 DB에서 저장 건수를 읽지 못했습니다.")
        else:
            st.subheader("문항과 평가")
            rows = []
            for kind in ("사전", "사례", "사후") if data["approved_quiz"] else ():
                quiz_ids = [item["quiz_id"] for item in data["approved_quiz"] if item["quiz_kind"] == kind]
                submitted = [quiz_answers[quiz_id] for quiz_id in quiz_ids if quiz_id in quiz_answers]
                # 사전 문항은 학습 전 실력 확인용이라 이 화면에서는 정답 수를 보여 주지 않습니다.
                correct = "—" if kind == "사전" or not submitted else f"{sum(submitted)}/{len(submitted)}개"
                rows.append({"구분": f"{kind} 문항", "제출": f"{len(submitted)}/{len(quiz_ids)}개", "정답": correct})
            rows.append({"구분": "종합 평가", "제출": f"{assessments}회", "정답": "—"})
            st.dataframe(rows, hide_index=True, width="stretch")
            if history:
                stages = {}
                for case_id, stage in history:
                    stages.setdefault(case_id, []).append(stage)
                st.subheader("A~E 코일 학습 기록")
                st.dataframe(
                    [{"코일": case_id, "거친 단계": " · ".join(steps)} for case_id, steps in stages.items()],
                    hide_index=True, width="stretch",
                )
    st.caption("학습 코드로 다시 들어오면 내 기록을 확인할 수 있습니다.")
