"""Staff-only overview, learner records and reviews."""
from collections import Counter
from hashlib import sha256
from types import SimpleNamespace

import streamlit as st

import pandas as pd

from course_quiz import completion, pass_needed
from learning import show_assessment_review, show_assessment_submission
from records_db import RecordsError, report_submission_id
from app_logging import get_logger

logger = get_logger("trainer_dashboard")


MENU = ("교육 현황", "교육 효과", "학습자 기록", "제출물 검토")
JOURNEY = "A~E 코일 학습"
CASE_KEYS = {
    JOURNEY: "journey_case_id",
    "정상 공정 이해": "normal_case",
    "이상 사례 분석": "analysis_id",
    "대응 훈련": "judgment_case",
}


def _activity(learner):
    return max(learner["started_at"], learner["last_visit"] or "", learner["last_activity_at"] or "")


def _position(learner):
    progress = learner["progress"]
    page = progress.get("learn_page", "학습 시작 전")
    step = progress.get("journey_step", 0)
    if page == JOURNEY and isinstance(step, int) and 0 <= step < 5:
        page = f"코일 학습 {'ABCDE'[step]}단계"
    case_id = progress.get(CASE_KEYS.get(progress.get("learn_page"))) or progress.get("journey_case_id")
    return page, case_id or "—"


def _submissions(learner):
    for form, (attempt, _) in sorted(learner["assessments"].items()):
        if "report" in attempt:
            yield ("평가", form), "review" in attempt
    for case_id, report in learner["progress"].get("reports", {}).items():
        feedback = learner["report_reviews"].get((case_id, report_submission_id(report)))
        yield ("인계", case_id), feedback is not None or bool(report.get("reviewed"))


def _identify_learners(roster):
    labels = {key: f"{learner['alias']} · {learner['started_at']}"
              for key, learner in roster.items()}
    repeats = Counter(labels.values())
    for key, label in labels.items():
        if repeats[label] > 1:
            label = f"{label} · {sha256(key.encode()).hexdigest()[:10]}"
        roster[key]["label"] = label


def _submission_label(kind, item):
    return f"{item}형 평가" if kind == "평가" else f"{item} 인계 보고"


def _review_item(roster, item):
    learner_key, (kind, name) = item
    return f"{roster[learner_key]['label']} · {_submission_label(kind, name)}"


def _overview(roster, pending):
    learning = sum(
        bool(learner["progress"].get("learn_page") or learner["last_visit"])
        and not any("report" in assessment for assessment, _ in learner["assessments"].values())
        for learner in roster.values()
    )
    assessed = sum(
        any("report" in assessment for assessment, _ in learner["assessments"].values())
        for learner in roster.values()
    )
    columns = st.columns(3)
    columns[0].metric("학습 중", f"{learning}명")
    columns[1].metric("평가 제출", f"{assessed}명")
    columns[2].metric("검토 대기", f"{len(pending)}건")
    st.subheader("검토 대기 제출물")
    if pending:
        st.button("검토 대기 열기", type="primary", on_click=st.session_state.update,
                  kwargs={"trainer_menu": "제출물 검토", "trainer_review_status": "검토 대기"})
        st.dataframe([
            {"닉네임": roster[key]["alias"], "제출물": _submission_label(*item)}
            for key, item in pending
        ], hide_index=True)
    else:
        st.info("검토를 기다리는 제출물이 없습니다.")


def _rate(correct, total):
    return f"{correct / total:.0%}" if total else "—"


def _effect(store, groups, roster, quiz_items):
    """사전·사후 문항으로 본 교육 효과: 평균 점수 변화, 수료율, 문항별 정답률."""
    pre = [item for item in quiz_items if item["quiz_kind"] == "사전"]
    post = [item for item in quiz_items if item["quiz_kind"] == "사후"]
    case = [item for item in quiz_items if item["quiz_kind"] == "사례"]
    if not pre or not post:
        st.info("사전·사후 문항이 없어 교육 효과를 계산할 수 없습니다.")
        return
    answers = {}
    for key, quiz_id, correct in store.training_quiz_answers(groups):
        if key in roster:
            answers.setdefault(key, {})[quiz_id] = bool(correct)

    def score(items, mine):
        return sum(mine[item["quiz_id"]] for item in items) if all(item["quiz_id"] in mine for item in items) else None

    rows = []
    for key, mine in answers.items():
        before, after = score(pre, mine), score(post, mine)
        result = completion(post, {quiz_id: SimpleNamespace(is_correct=ok) for quiz_id, ok in mine.items()})
        # 학습자 화면과 같은 규칙: 사후 문항, 사례 문항, 종합 평가를 모두 마쳐야 수료를 판정합니다.
        finished = (result is not None and all(item["quiz_id"] in mine for item in case)
                    and any("report" in attempt for attempt, _ in roster[key]["assessments"].values()))
        rows.append({"닉네임": roster[key]["alias"], "사전": before, "사후": after,
                     "변화": None if before is None or after is None else after - before,
                     "수료": ("수료" if result["passed"] else "미수료") if finished
                     else ("평가 진행 중" if result is not None else "—")})
    both = [row for row in rows if row["변화"] is not None]
    finished = [row for row in rows if row["수료"] in ("수료", "미수료")]

    columns = st.columns(4)
    columns[0].metric("사전·사후 모두 제출", f"{len(both)}명", help="사전 10문항과 사후 10문항을 모두 낸 학습자만 비교합니다.")
    if both:
        before = sum(row["사전"] for row in both) / len(both)
        after = sum(row["사후"] for row in both) / len(both)
        columns[1].metric("사전 평균", f"{before:.1f}/{len(pre)}")
        columns[2].metric("사후 평균", f"{after:.1f}/{len(post)}", f"{after - before:+.1f}문항")
    else:
        columns[1].metric("사전 평균", "—")
        columns[2].metric("사후 평균", "—")
    passed = sum(row["수료"] == "수료" for row in finished)
    columns[3].metric("수료율", _rate(passed, len(finished)),
                      help=f"평가 3단계를 모두 마친 학습자 중 사후 {len(post)}개 중 {pass_needed(len(post))}개 이상 맞힌 비율입니다.")
    st.caption(f"수료 기준 · 학습 평가 3단계(사후, 사례, 종합 평가) 완료 + 사후 문항 {len(post)}개 중 "
               f"{pass_needed(len(post))}개 이상 정답 · "
               "같은 담당 범위 학습자만 집계합니다.")
    if not rows:
        st.info("아직 사전·사후 문항을 제출한 학습자가 없습니다.")
        return

    st.subheader("문항별 정답률")
    post_by_pair = {item["pair_no"]: item for item in post}
    question_rows = []
    for item in pre:
        pair = post_by_pair.get(item["pair_no"])
        pre_done = [mine[item["quiz_id"]] for mine in answers.values() if item["quiz_id"] in mine]
        post_done = [mine[pair["quiz_id"]] for mine in answers.values() if pair and pair["quiz_id"] in mine]
        question_rows.append({"문항": item["question"], "사전 정답률": _rate(sum(pre_done), len(pre_done)),
                              "사후 정답률": _rate(sum(post_done), len(post_done)), "응답 수(사전/사후)": f"{len(pre_done)}/{len(post_done)}"})
    st.dataframe(question_rows, hide_index=True, width="stretch")
    st.caption("사후 정답률이 낮은 문항은 관련 학습 화면을 보완할 후보입니다.")

    st.subheader("학습자별 점수")
    table = pd.DataFrame(rows)
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("학습자별 점수 CSV 내려받기", table.to_csv(index=False).encode("utf-8-sig"),
                       "roll_watch_effect.csv", "text/csv")


def _show_report(learner, case_id):
    report = learner["progress"]["reports"][case_id]
    st.text(report["judgment"])
    st.text(report["memo"])
    feedback = learner["report_reviews"].get((case_id, report_submission_id(report)))
    if feedback is not None:
        st.markdown("**교육 담당자 피드백**")
        st.text(feedback)


def _learners(roster):
    query = st.text_input("닉네임 검색").strip().casefold()
    keys = [key for key, learner in roster.items() if query in learner["alias"].casefold()]
    if not keys:
        st.info("조건에 맞는 학습 기록이 없습니다.")
        return
    st.dataframe([
        {"닉네임": roster[key]["alias"], "최근 저장 단계": _position(roster[key])[0],
         "코일": _position(roster[key])[1], "마지막 활동": _activity(roster[key])}
        for key in keys
    ], hide_index=True)
    key = st.selectbox("상세 기록 열기", keys, index=None,
                       format_func=lambda value: roster[value]["label"])
    if key is None:
        return
    learner = roster[key]
    st.subheader(f"{learner['alias']}의 학습 기록")
    stage, coil = _position(learner)
    st.write(f"{stage} · 코일 {coil} · 마지막 활동 {_activity(learner)}")
    st.caption(f"예비 판단 {learner['judgments']}건 · DB 문항 응답 {learner['quiz_answers']}건")
    drafts = len(learner["progress"].get("practice_report_drafts", {}))
    if drafts:
        st.caption(f"보고 연습 임시저장 {drafts}건")
    submissions = list(_submissions(learner))
    if not submissions:
        st.info("제출된 인계 보고나 평가가 없습니다.")
    for (kind, item), reviewed in submissions:
        status = "검토 완료" if reviewed else "검토 대기"
        with st.expander(f"{_submission_label(kind, item)} · {status}"):
            if kind == "평가":
                show_assessment_submission(item, learner["assessments"][item][0])
            else:
                _show_report(learner, item)


def _review(store, roster, groups, submissions):
    status = st.radio("검토 상태", ("검토 대기", "검토 완료"), horizontal=True, key="trainer_review_status")
    choices = [item for item, reviewed in submissions if reviewed == (status == "검토 완료")]
    if not choices:
        st.info(f"{status} 상태인 제출물이 없습니다.")
        return
    selected = st.selectbox("검토할 제출물", choices, format_func=lambda item: _review_item(roster, item))
    key, (kind, item) = selected
    learner = roster[key]

    def finish(saved):
        if saved:
            st.session_state.trainer_review_saved = True
            st.rerun()
        st.warning("제출물이나 검토 상태가 변경됐어요. 최신 기록을 다시 불러와 주세요.")

    if kind == "평가":
        attempt, original = learner["assessments"][item]
        form_key = sha256(f"{key}:{kind}:{item}:{original}".encode()).hexdigest()
        show_assessment_review(item, attempt, form_key, lambda graded: finish(
            store.save_assessment_review(groups, key, item, original, graded)
        ))
        return

    _show_report(learner, item)
    if status == "검토 완료":
        return
    report = learner["progress"]["reports"][item]
    submission = report_submission_id(report)
    form_key = sha256(f"{key}:{kind}:{item}:{submission}".encode()).hexdigest()
    with st.form(f"staff_report_{form_key}"):
        feedback = st.text_area("인계 보고 피드백", max_chars=1200)
        submitted = st.form_submit_button("검토 완료", type="primary")
    if submitted:
        if not feedback.strip():
            st.warning("학습자에게 전달할 피드백을 입력해 주세요.")
            return
        finish(store.save_report_review(groups, key, item, submission, learner["revision"], feedback.strip()))


def show_trainer_dashboard(store, trainer, quiz_items=()):
    groups = trainer["groups"]
    st.sidebar.title("ROLL WATCH")
    st.sidebar.text(trainer["name"])
    page = st.sidebar.radio("교육 담당자 메뉴", MENU, label_visibility="collapsed", key="trainer_menu")
    st.sidebar.button("최신 기록 불러오기")
    if st.sidebar.button("코드 입력 화면으로", key="trainer_logout"):
        st.session_state.clear()
        st.rerun()
    st.title(page)
    if st.session_state.pop("trainer_review_saved", False):
        st.success("검토 결과를 저장했어요.")

    try:
        roster = store.training_roster(groups)
        roster = dict(sorted(roster.items(), key=lambda item: _activity(item[1]), reverse=True))
        _identify_learners(roster)
        submissions = [((key, item), reviewed) for key, learner in roster.items()
                       for item, reviewed in _submissions(learner)]
        if page == "교육 현황":
            _overview(roster, [item for item, reviewed in submissions if not reviewed])
        elif page == "교육 효과":
            _effect(store, groups, roster, quiz_items)
        elif page == "학습자 기록":
            _learners(roster)
        else:
            _review(store, roster, groups, submissions)
    except RecordsError:
        logger.exception("교육 담당자 화면 처리 실패 · 화면=%s", page)
        st.error("교육 기록을 처리하지 못했어요. 기록 DB 연결과 스키마를 확인해 주세요.")
