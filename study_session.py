"""Code entry and durable UI progress for a learner's session."""
import json
import re
from threading import Lock

import streamlit as st

from records_db import ACCESS_CODE_PATTERN, LEGACY_ACCESS_CODE_PATTERN, RecordsError
from trainer_access import show_trainer_login
from app_logging import get_logger

logger = get_logger("study_session")


PROGRESS_KEYS = {
    "learn_page", "dashboard_checkpoints", "overview_zoomed", "learn",
    "normal_case", "analysis_product", "analysis_id", "analysis_evidence", "analysis_review_steps",
    "training_id", "judgment_case", "practice_judgments", "practice_report_drafts",
    "reports", "learning_attempts", "db_course_complete",
    "journey_case_id", "journey_step", "journey_quiz_draft", "course_quiz_drafts", "checkpoint_picks",
}
PROGRESS_PREFIXES = ("stage_", "var_", "journey_inspected_stand_", "journey_c_stand_")


class _ProgressSave:
    def __init__(self, payload, revision):
        self.saved = (payload, revision)
        self.lock = Lock()

    def __getstate__(self):
        return self.saved

    def __setstate__(self, saved):
        self.__init__(*saved)


def format_code(key):
    if ACCESS_CODE_PATTERN.fullmatch(key) or (len(key) == 8 and key.isdecimal()):
        return key
    group_size = 4 if len(key) == 8 else 8
    return "-".join(key[index:index + group_size].upper() for index in range(0, len(key), group_size))


def _tracked(key):
    return key in PROGRESS_KEYS or key.startswith(PROGRESS_PREFIXES)


def _restore(records, *, view_records=False):
    saved = records.load_progress()
    if saved is None:
        st.warning("등록된 학습 코드가 없습니다. 입력한 코드를 확인해 주세요.")
        return
    payload, revision = saved
    progress = {key: value for key, value in json.loads(payload).items() if _tracked(key)}
    _merge_assessments(progress, records.assessments())
    access_code = records.access_code()
    st.session_state.clear()
    st.session_state.update(progress)
    st.session_state.update({
        "study_code": records.session_key,
        "study_access_code": access_code,
        "study_progress_save": _ProgressSave(payload, revision),
        "study_view_records": view_records,
    })
    st.rerun()


def _merge_assessments(state, saved):
    if saved:
        attempts = state.setdefault("learning_attempts", {})
        for form, saved_attempt in saved.items():
            current = attempts.get(form, {})
            if "report" not in current:
                attempts[form] = saved_attempt
            elif "review" in saved_attempt:
                current["review"] = saved_attempt["review"]


def refresh_assessments(records):
    try:
        _merge_assessments(st.session_state, records.assessments())
    except RecordsError:
        logger.exception("교육 담당자 평가 조회 실패")
        st.warning("최근 교육 담당자 평가를 불러오지 못했습니다.")


def _open(records, *, view_records=False):
    try:
        _restore(records, view_records=view_records)
    except (RecordsError, ValueError, AttributeError):
        logger.exception("학습 기록 복원 실패 · 기록 보기=%s", view_records)
        st.error("학습 기록을 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.")


def _open_code(store, raw_code, *, view_records=False):
    code = re.sub(r"[\s-]+", "", raw_code).upper()
    if re.fullmatch(r"[0-9A-F]{32}", code):
        _open(store.for_session(code.lower()), view_records=view_records)
        return
    if not (ACCESS_CODE_PATTERN.fullmatch(code) or LEGACY_ACCESS_CODE_PATTERN.fullmatch(code)):
        st.warning("발급받은 학습 코드 전체를 입력해 주세요. 코드는 영문 1자와 숫자 6자리예요 (예: L934893).")
        return
    try:
        records = store.for_access_code(code)
    except RecordsError:
        logger.exception("학습 코드 조회 실패")
        st.error("학습 코드를 확인하지 못했어요. 잠시 뒤 다시 시도해 주세요.")
        return
    if records is None:
        st.warning("등록된 학습 코드가 없습니다. 입력한 코드를 확인해 주세요.")
        return
    _open(records, view_records=view_records)


def _show_start(store, accounts):
    with st.container(key="study_entry"):
        st.title("ROLL WATCH")
        st.caption("압파(압연의 파트너) · 냉간압연 공정 학습")
        st.write("제철소 3D 모형과 공정 데이터로 냉간압연을 배우는 신입사원 교육이에요. "
                 "처음이라면 왼쪽에서 닉네임을 넣고 시작하세요.")
        learner_tab, trainer_tab = st.tabs(("학습자", "교육 담당자"))
        with learner_tab:
            _show_learner_entry(store)
        with trainer_tab:
            show_trainer_login(accounts)


def _show_learner_entry(store):
    # UAT 4차 디자인 검토: 처음 온 사람이 먼저 보도록 신규 칸을 왼쪽에 두고, 진한 버튼은 신규 쪽에만 둡니다.
    new, existing = st.columns(2, gap="medium")
    with existing.container(key="study_entry_existing"):
        st.subheader("이어서 할게요")
        with st.form("study_code_entry", border=False):
            code = st.text_input("학습 코드", type="password", max_chars=80, placeholder="영문 1자 + 숫자 6자리 (예: L934893)")
            resume_clicked = st.form_submit_button("이어서 학습", width="stretch")
            records_clicked = st.form_submit_button("내 학습 기록", width="stretch")
        if resume_clicked or records_clicked:
            _open_code(store, code, view_records=records_clicked)

    with new.container(key="study_entry_new"):
        st.subheader("처음 왔어요")
        issued = st.session_state.get("study_issued_code")
        if issued and len(issued) == 32:
            try:
                issued = store.for_session(issued).access_code()
            except RecordsError:
                logger.exception("발급된 학습 코드 재조회 실패")
                st.error("기존 코드를 확인하지 못했어요. 잠시 뒤 다시 시도해 주세요.")
                return
            st.session_state.study_issued_code = issued
        if issued:
            st.code(format_code(issued), language=None)
            st.caption("다음에 이어서 학습할 때 쓸 코드예요. 복사해서 보관하세요.")
            if st.button("학습 시작", key="start_issued_study", type="primary", width="stretch"):
                _open_code(store, issued)
            return
        with st.form("study_registration", border=False):
            nickname = st.text_input("닉네임", max_chars=30).strip()
            # 학습 기록에 개인 정보가 남지 않도록 닉네임만 받습니다.
            st.caption("실명 · 사번 쓰지 마세요.")
            submitted = st.form_submit_button("학습 코드 발급", type="primary", width="stretch")
        if submitted:
            if not nickname:
                st.warning("닉네임을 입력해 주세요.")
                return
            try:
                st.session_state.study_issued_code = store.issue_session(nickname).access_code()
            except RecordsError:
                logger.exception("학습 코드 발급 실패")
                st.error("코드를 발급하지 못했어요. 기록 DB가 연결되어 있는지 확인해 주세요.")
            else:
                st.rerun()


def require_study(store, accounts):
    key = st.session_state.get("study_code")
    if not key:
        _show_start(store, accounts)
        st.stop()
    records = store.for_session(key)
    if "study_access_code" not in st.session_state:
        try:
            st.session_state.study_access_code = records.access_code()
        except RecordsError:
            logger.exception("세션의 학습 코드 조회 실패 (스키마 확인 필요)")
            st.error("학습 코드를 불러오지 못했어요. 기록 DB에 최신 스키마를 적용해 주세요.")
            st.stop()
    if st.session_state.get("study_progress_conflict"):
        st.title("학습 위치 다시 불러오기")
        st.info("다른 탭이나 기기에서 이 코드의 기록이 갱신됐어요.")
        if st.button("최신 위치에서 이어가기", type="primary"):
            _open(records)
        if st.button("코드 입력 화면으로"):
            st.session_state.clear()
            st.rerun()
        st.stop()
    return records


def record_case_visit(records, case_id, *screens):
    seen = st.session_state.setdefault("_recorded_case_visits", set())
    missing = [screen for screen in dict.fromkeys(screens) if (case_id, screen) not in seen]
    if missing:
        records.visit(case_id, *missing)
        seen.update((case_id, screen) for screen in missing)


def save_progress(records):
    progress = st.session_state.get("study_progress_save")
    if progress is None:
        # A session opened before a Streamlit code reload still has the old keys.
        progress = _ProgressSave(st.session_state.study_saved_payload, st.session_state.study_revision)
        st.session_state.study_progress_save = progress
    try:
        with progress.lock:
            payload = json.dumps({
                key: value for key, value in st.session_state.items() if _tracked(key)
            }, ensure_ascii=False, sort_keys=True)
            saved_payload, saved_revision = progress.saved
            if payload == saved_payload:
                return True
            revision = records.save_progress(payload, saved_revision)
            if revision is not None:
                # Session-state assignments can yield to a rerun after the DB commit.
                progress.saved = (payload, revision)
                return True
    except RecordsError:
        logger.exception("학습 위치 저장 실패 · 화면=%s", st.session_state.get("learn_page"))
        st.warning("현재 학습 위치를 저장하지 못했어요. 잠시 뒤 같은 화면에서 다시 시도해 주세요.")
        return False
    st.session_state.study_progress_conflict = True
    st.warning("다른 탭에서 기록이 갱신됐어요. 화면을 다시 불러오면 최신 위치에서 이어갈 수 있어요.")
    return False


def show_study_controls(records):
    viewing = st.session_state.study_view_records
    with st.sidebar.expander("내 학습 코드"):
        st.code(format_code(st.session_state.study_access_code), language=None)
    if not viewing and st.sidebar.button("내 학습 기록", key="sidebar_study_records"):
        if save_progress(records):
            st.session_state.study_view_records = True
            st.session_state.scroll_to_page_top = True
            st.rerun()
    if st.sidebar.button("저장하고 나가기", key="leave_study"):
        if viewing or save_progress(records):
            st.session_state.clear()
            st.rerun()


def continue_from_records(records):
    if st.button("마지막 위치에서 이어가기", key="continue_from_records", type="primary"):
        _open(records)


def remembered_selectbox(label, options, *, key, **kwargs):
    if key in st.session_state and st.session_state[key] not in options:
        del st.session_state[key]
    return st.selectbox(label, options, key=key, **kwargs)
