"""Staff-only overview, learner records and reviews."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from types import SimpleNamespace

import streamlit as st

import pandas as pd

from course import build_menus
from course_quiz import completion, pass_needed
from learning import REVIEW_CRITERIA, show_assessment_review, show_assessment_submission
from records_db import ACCESS_CODE_PREFIX, RecordsError, report_submission_id
from study_session import format_code
from app_logging import get_logger

logger = get_logger("trainer_dashboard")


MENU = ("교육 현황", "교육 효과", "학습자 기록", "제출물 검토")
KST = timezone(timedelta(hours=9))
# 시험 기록 규칙: 운영 가이드의 [시험]과, 팀이 실제로 써 온 TEST_ (대소문자 무관)로 시작하는 닉네임은 시험 기록입니다.
TEST_PREFIXES = ("[시험]", "test_")
TEST_PREFIX_TEXT = "[시험] 또는 TEST_"
STAGES = tuple(build_menus(has_pre_quiz=True, has_journey=True))
# 저장된 화면이 없으면 앱은 첫 메뉴(냉간압연 미리보기)를 엽니다. 담당자 화면도 같은 곳으로 셉니다.
FIRST_STAGE = STAGES[0]
# 종합 평가 채점 기준 가운데 인계 보고에 해당하는 항목입니다. 첫 항목(예비 판단)은 보고 밖의 활동이라 뺍니다.
REPORT_CRITERIA = REVIEW_CRITERIA[1:]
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


def _idle_days(learner, now):
    try:
        last = datetime.fromisoformat(_activity(learner)[:19])
    except ValueError:
        return None
    return (now - last).days


def _is_test(learner):
    return learner["alias"].strip().casefold().startswith(TEST_PREFIXES)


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


def _overview(roster, pending, results):
    learning = sum(
        bool(learner["progress"].get("learn_page") or learner["last_visit"])
        and not any("report" in assessment for assessment, _ in learner["assessments"].values())
        for learner in roster.values()
    )
    assessed = sum(
        any("report" in assessment for assessment, _ in learner["assessments"].values())
        for learner in roster.values()
    )
    passed = sum(row["수료"] == "수료" for row in results.values())
    columns = st.columns(4)
    columns[0].metric("학습 중", f"{learning}명")
    columns[1].metric("평가 제출", f"{assessed}명")
    columns[2].metric("수료", f"{passed}명", help="학습 평가 3단계를 마치고 사후 문항 기준을 넘은 학습자예요.")
    columns[3].metric("검토 대기", f"{len(pending)}건")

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

    _stage_counts(roster)
    _idle_learners(roster, results)


def _stage_counts(roster):
    """학습자가 마지막으로 본 화면별 인원. 한 화면에 몰리면 그 화면이 어렵다는 신호입니다."""
    st.subheader("단계별 인원")
    counts = Counter(learner["progress"].get("learn_page") or FIRST_STAGE for learner in roster.values())
    stages = [*STAGES, *sorted(set(counts) - set(STAGES))]
    st.dataframe(
        [{"단계": stage, "인원": counts.get(stage, 0)} for stage in stages],
        hide_index=True, width="stretch",
        column_config={"인원": st.column_config.ProgressColumn(
            "인원", format="%d명", min_value=0, max_value=max(len(roster), 1))},
    )
    st.caption("학습자가 마지막으로 본 화면 기준이에요. 한 단계에 사람이 몰려 있으면 그 화면을 먼저 살펴보세요.")


def _idle_learners(roster, results, now=None):
    """수료 판정 전인데 한동안 활동이 없는 학습자. 담당자가 먼저 연락할 사람입니다."""
    st.subheader("멈춘 학습자")
    days = st.columns([1, 3])[0].number_input("활동이 없는 기간(일)", min_value=1, max_value=60, value=3, step=1,
                                             key="trainer_idle_days")
    now = now or datetime.now(KST).replace(tzinfo=None)
    rows = []
    for key, learner in roster.items():
        if results.get(key, {}).get("수료") in ("수료", "미수료"):
            continue
        idle = _idle_days(learner, now)
        if idle is not None and idle >= days:
            rows.append({"닉네임": learner["alias"], "마지막 화면": learner["progress"].get("learn_page") or FIRST_STAGE,
                         "마지막 활동": _activity(learner), "쉰 날": f"{idle}일"})
    if not rows:
        st.info(f"{days}일 넘게 멈춘 학습자가 없어요.")
        return
    rows.sort(key=lambda row: row["마지막 활동"])
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption("수료 판정 전인 학습자만 보여요. 오래 멈춘 사람부터 연락해 보세요.")


def _rate(correct, total):
    return f"{correct / total:.0%}" if total else "—"


def _quiz_groups(quiz_items):
    return tuple([item for item in quiz_items if item["quiz_kind"] == kind] for kind in ("사전", "사후", "사례"))


def _results(store, groups, roster, quiz_items):
    """학습자별 사전·사후 점수와 수료 상태. 교육 현황과 교육 효과가 같은 규칙으로 셉니다."""
    pre, post, case = _quiz_groups(quiz_items)
    if not pre or not post:
        return {}
    answers = {}
    for key, quiz_id, correct in store.training_quiz_answers(groups):
        if key in roster:
            answers.setdefault(key, {})[quiz_id] = bool(correct)

    def score(items, mine):
        return sum(mine[item["quiz_id"]] for item in items) if all(item["quiz_id"] in mine for item in items) else None

    rows = {}
    for key, mine in answers.items():
        before, after = score(pre, mine), score(post, mine)
        result = completion(post, {quiz_id: SimpleNamespace(is_correct=ok) for quiz_id, ok in mine.items()})
        # 학습자 화면과 같은 규칙: 사후 문항, 사례 문항, 종합 평가를 모두 마쳐야 수료를 판정합니다.
        finished = (result is not None and all(item["quiz_id"] in mine for item in case)
                    and any("report" in attempt for attempt, _ in roster[key]["assessments"].values()))
        rows[key] = {"닉네임": roster[key]["alias"], "사전": before, "사후": after,
                     "변화": None if before is None or after is None else after - before,
                     "수료": ("수료" if result["passed"] else "미수료") if finished
                     else ("평가 진행 중" if result is not None else "—"),
                     "_answers": mine}
    return rows


def _effect(roster, quiz_items, results):
    """사전·사후 문항으로 본 교육 효과: 평균 점수 변화, 수료율, 문항별 정답률."""
    pre, post, _ = _quiz_groups(quiz_items)
    if not pre or not post:
        st.info("사전·사후 문항이 없어 교육 효과를 계산할 수 없습니다.")
        return
    answers = {key: row["_answers"] for key, row in results.items()}
    rows = [{name: value for name, value in row.items() if name != "_answers"} for row in results.values()]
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
                      f"{passed}/{len(finished)}명 수료" if finished else None, delta_color="off", delta_arrow="off",
                      help=f"평가 3단계를 모두 마친 학습자만 분모로 셉니다. 그중 사후 {len(post)}개 중 "
                           f"{pass_needed(len(post))}개 이상 맞힌 비율이에요. 사전·사후 평균과 대상 인원이 다를 수 있어요.")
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
                              "사후 정답률": _rate(sum(post_done), len(post_done)), "응답 수(사전/사후)": f"{len(pre_done)}/{len(post_done)}",
                              "_order": sum(post_done) / len(post_done) if post_done else 2})
    # 사후 정답률이 낮은 문항부터 보여 줍니다. 아직 사후 응답이 없는 문항은 맨 아래로 보냅니다.
    question_rows.sort(key=lambda row: row.pop("_order"))
    st.dataframe(question_rows, hide_index=True, width="stretch")
    st.caption("사후 정답률이 낮은 문항부터 보여요. 위쪽 문항이 관련 학습 화면을 보완할 후보예요.")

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


def _code(learner):
    """학습자가 이어하기에 쓰는 학습 코드. 코드가 발급되지 않은 예전 기록은 '—'."""
    code = (learner.get("access_code") or "").removeprefix(ACCESS_CODE_PREFIX)
    return format_code(code) if code else "—"


def _learners(roster):
    query = st.text_input("닉네임·학습 코드 검색",
                          help="학습자가 코드를 잃어버렸을 때 닉네임으로 찾아 학습 코드를 알려 줄 수 있어요.").strip().casefold()
    compact = query.replace("-", "")
    keys = [key for key, learner in roster.items()
            if query in learner["alias"].casefold() or (compact and compact in _code(learner).replace("-", "").casefold())]
    if not keys:
        st.info("조건에 맞는 학습 기록이 없습니다.")
        return
    st.dataframe([
        {"닉네임": roster[key]["alias"], "학습 코드": _code(roster[key]), "최근 저장 단계": _position(roster[key])[0],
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
    st.caption(f"학습 코드 **{_code(learner)}** · 학습자가 이 코드로 이어서 학습할 수 있어요.")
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
    st.caption(f"{status} {len(choices)}건 · 저장하면 다음 제출물이 자동으로 열려요." if status == "검토 대기"
               else f"{status} {len(choices)}건")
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
    with st.container(border=True, key="report_criteria"):
        st.markdown("**피드백 기준** · 좋은 인계 보고에 들어가야 할 것")
        st.markdown("\n".join(f"- {criterion}" for criterion in REPORT_CRITERIA))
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
    hide_tests = st.sidebar.toggle("시험 학습자 빼고 보기", value=True, key="trainer_hide_tests",
                                   help=f"닉네임이 {TEST_PREFIX_TEXT}로 시작하는 학습자를 집계와 목록에서 빼요.")
    if st.sidebar.button("코드 입력 화면으로", key="trainer_logout"):
        st.session_state.clear()
        st.rerun()
    st.title(page)
    if st.session_state.pop("trainer_review_saved", False):
        st.success("검토 결과를 저장했어요. 남은 검토 대기 제출물이 있으면 바로 아래에 열려요.")

    try:
        roster = store.training_roster(groups)
        if hide_tests:
            hidden = sum(_is_test(learner) for learner in roster.values())
            roster = {key: learner for key, learner in roster.items() if not _is_test(learner)}
            if hidden:
                st.sidebar.caption(f"시험 학습자 {hidden}명을 뺐어요.")
        roster = dict(sorted(roster.items(), key=lambda item: _activity(item[1]), reverse=True))
        _identify_learners(roster)
        submissions = [((key, item), reviewed) for key, learner in roster.items()
                       for item, reviewed in _submissions(learner)]
        if page == "교육 현황":
            _overview(roster, [item for item, reviewed in submissions if not reviewed],
                      _results(store, groups, roster, quiz_items))
        elif page == "교육 효과":
            _effect(roster, quiz_items, _results(store, groups, roster, quiz_items))
        elif page == "학습자 기록":
            _learners(roster)
        else:
            _review(store, roster, groups, submissions)
    except RecordsError:
        logger.exception("교육 담당자 화면 처리 실패 · 화면=%s", page)
        st.error("교육 기록을 처리하지 못했어요. 기록 DB 연결과 스키마를 확인해 주세요.")
