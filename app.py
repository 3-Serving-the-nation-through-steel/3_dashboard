"""ROLL WATCH 냉간압연 공정 학습 앱: 시작, 메뉴와 화면 연결."""
from hmac import compare_digest
from os import getenv
from pathlib import Path
import sqlite3

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from course import (
    Course, MENU_ANALYSIS, MENU_ASSESSMENT, MENU_GLOSSARY, MENU_JOURNEY, MENU_NORMAL, MENU_PRE_QUIZ,
    MENU_PREVIEW, MENU_RESULTS, MENU_TRAINING,
)
from course_quiz import load_course_responses
from data_utils import load_cases, source_label
from db_bridge import BASE as DB_DIRECTORY, course_quiz_items, load_service_cases
from learning import RESERVED_CASE_IDS
from records_db import RecordsError, open_study
from screens_assessment import show_assessment_page, show_results
from screens_cases import show_analysis, show_training
from screens_learning import show_glossary_page, show_journey, show_normal, show_pre_quiz, show_preview
from study_session import require_study, save_progress, show_study_controls
from page_guide import show_page_guide
from study_tools import show_question_helper
from trainer_access import active_trainer, trainer_accounts
from trainer_dashboard import show_trainer_dashboard
from app_logging import get_logger

logger = get_logger("app")

SCREENS = {
    MENU_PREVIEW: show_preview,
    MENU_PRE_QUIZ: show_pre_quiz,
    MENU_NORMAL: show_normal,
    MENU_GLOSSARY: show_glossary_page,
    MENU_JOURNEY: show_journey,
    MENU_ANALYSIS: show_analysis,
    MENU_TRAINING: show_training,
    MENU_ASSESSMENT: show_assessment_page,
    MENU_RESULTS: show_results,
}


@st.cache_data
def service_cases(path, assessment_ids, file_version, preview_candidates):
    # 파일 수정 시각(file_version)이 바뀌면 캐시를 새로 만듭니다.
    return load_service_cases(path, assessment_ids, preview_candidates=preview_candidates)


@st.cache_data
def trainer_quiz_items(path, file_version, preview_candidates):
    return course_quiz_items(path, preview_candidates=preview_candidates)


def secret_section(name):
    try:
        return st.secrets.get(name, {})
    except StreamlitSecretNotFoundError:
        return {}


def candidate_preview_enabled():
    return secret_section("service_preview").get("preview_candidates") is True


def require_demo_login():
    """ROLL_WATCH_REQUIRE_LOGIN=1일 때만 Secrets의 [demo_login] 계정으로 로그인 화면을 보여 줍니다."""
    if st.session_state.get("role") == "trainee":
        return
    account = secret_section("demo_login")
    username, password = account.get("username"), account.get("password")
    st.title("ROLL WATCH")
    st.subheader("코일 한 건으로 배우는 냉간압연")
    if not (isinstance(username, str) and isinstance(password, str) and username and password):
        st.error("시연 로그인이 켜져 있지만 Secrets에 [demo_login] 계정이 없습니다.")
        st.stop()
    st.info("합성 데이터 · 교육용 시연 · 실제 설비 기준 아님 · AI 예측은 참고")
    with st.form("login"):
        entered_user = st.text_input("아이디")
        entered_password = st.text_input("비밀번호", type="password")
        submit = st.form_submit_button("로그인", type="primary")
    if submit:
        if compare_digest(entered_user.encode(), username.encode()) and \
                compare_digest(entered_password.encode(), password.encode()):
            st.session_state.role = "trainee"
            st.rerun()
        st.error("아이디 또는 비밀번호를 확인해 주세요.")
    if account.get("show_on_login") is True:
        st.caption(f"신입사원 시연 계정 · {username} / {password}")
    st.stop()


def show_navigation(course):
    st.sidebar.title("ROLL WATCH")
    st.sidebar.caption("신입사원")
    menus = course.menus
    last_unlocked = course.unlocked_step()
    # 이전 화면에서 쓰던 번호가 붙은 메뉴 이름도 복원합니다.
    saved_page = st.session_state.get("learn_page", menus[0])
    if saved_page not in menus:
        saved_page = saved_page.partition(" ")[2]
    st.session_state.learn_page = saved_page if saved_page in menus[:last_unlocked + 1] else menus[last_unlocked]

    # 열린 마지막 메뉴가 지금 진행 중인 단계이자, 잠긴 메뉴를 막고 있는 단계입니다.
    current_step = menus[last_unlocked]
    # 선택 학습(A~E)은 단계 수에 넣지 않습니다. 넣으면 용어 사전을 마치자마자 A~E와 다음 단계가 함께 열려
    # A~E 화면에서도 '6/9'처럼 한 칸 앞서 보였습니다 (UAT 3차).
    required = [menu for menu in menus if menu != MENU_JOURNEY]
    position = required.index(current_step) + 1 if current_step in required else len(required)
    st.sidebar.progress(position / len(required), text=f"진행 {position}/{len(required)}단계 · {current_step}")
    # 길라잡이: 지금 보고 있는 화면에서 할 일과 다음 메뉴가 열리는 조건 (UAT 4차).
    show_page_guide(MENU_RESULTS if st.session_state.get("study_view_records") else st.session_state.learn_page)
    lock_hint = f"‘{current_step}’의 확인 활동을 먼저 마쳐 주세요."
    # 메뉴 그룹의 key는 테마에서 다른 사이드바 버튼과 구분하는 데 쓰입니다.
    with st.sidebar.container(key="learning_navigation", gap=None):
        for index, menu in enumerate(menus):
            locked = index > last_unlocked
            st.button(
                # 잠긴 메뉴는 글자색만 흐려서 잠긴 줄 몰랐습니다 (UAT 4차 디자인 검토).
                ("🔒 " if locked else "") + (f"{menu} (선택)" if menu == MENU_JOURNEY else menu),
                key=f"menu_{menu}", width="stretch",
                type="primary" if st.session_state.learn_page == menu else "tertiary",
                disabled=locked, help=lock_hint if locked else None,
                on_click=course.change_page, args=(menu,),
            )


def scroll_to_top_if_requested():
    if not st.session_state.pop("scroll_to_page_top", False):
        return
    # 메뉴나 평가 단계가 연속해서 바뀌어도 각 전환에 한 번씩 실행합니다.
    scroll_request = st.session_state.get("scroll_request", 0) + 1
    st.session_state.scroll_request = scroll_request
    st.sidebar.html(
        f"""<script data-scroll-request="{scroll_request}">
        requestAnimationFrame(() => {{
            const main = document.querySelector('[data-testid="stMain"]');
            main?.scrollTo({{top: 0, behavior: 'instant'}});
            window.scrollTo({{top: 0, behavior: 'instant'}});
        }});
        </script>""",
        unsafe_allow_javascript=True,
    )


# ── 1. 시작: 테마, 기록 DB, 교육 담당자·학습자 입장 ──
st.set_page_config(page_title="ROLL WATCH | 냉간압연 공정 학습", layout="wide", page_icon="🏭")
st.html(Path(__file__).with_name("theme.css"))
st.html(Path(__file__).with_name("theme_picker.html"), unsafe_allow_javascript=True)
st.html(Path(__file__).with_name("radio_names.html"), unsafe_allow_javascript=True)
require_login = getenv("ROLL_WATCH_REQUIRE_LOGIN") == "1"
service_path = DB_DIRECTORY / "service.db"
# 테스트는 ROLL_WATCH_RECORDS_DB로 임시 기록 DB를 지정합니다.
records_path = Path(getenv("ROLL_WATCH_RECORDS_DB") or DB_DIRECTORY / "learning_records.db")
try:
    records_store = open_study(records_path, seed_path=DB_DIRECTORY / "local.db")
except RecordsError as exc:
    logger.exception("기록 DB를 열지 못해 앱을 멈춥니다")
    st.error(str(exc))
    st.stop()
accounts = trainer_accounts()
trainer = active_trainer(accounts)
if trainer:
    try:
        quiz_items = trainer_quiz_items(service_path, service_path.stat().st_mtime_ns, candidate_preview_enabled())
    except (OSError, ValueError, sqlite3.Error):
        logger.exception("교육 효과 집계용 문항을 읽지 못했습니다")
        quiz_items = ()
    show_trainer_dashboard(records_store, trainer, quiz_items)
    st.stop()
records = require_study(records_store, accounts)

# ── 2. 학습 데이터 ──
sqlite_mode = service_path.exists() and getenv("ROLL_WATCH_USE_SQLITE") != "0"
try:
    data = (service_cases(
        service_path, tuple(sorted(RESERVED_CASE_IDS)), service_path.stat().st_mtime_ns,
        candidate_preview_enabled(),
    ) if sqlite_mode else load_cases())
except (OSError, UnicodeError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
    logger.exception("학습 데이터를 읽지 못했습니다 (%s)", "service.db" if sqlite_mode else "사례 파일")
    st.error(f"데이터 파일을 확인하세요: {exc}")
    st.stop()
course = Course(data, records, records if sqlite_mode else None, sqlite_mode, service_path)
if course.pre_items or course.post_items:
    course.course_responses = load_course_responses(records)
if not course.normals and not course.journey_enabled:
    st.error("정상 학습 사례가 없습니다.")
    st.stop()
# Streamlit은 버튼 클릭 시 코드를 다시 실행하므로 진행 상태를 보관합니다.
for key in ("learn", "reports"):
    st.session_state.setdefault(key, {})

if require_login:
    require_demo_login()

# ── 3. 사이드바 ──
show_navigation(course)
page = MENU_RESULTS if st.session_state.study_view_records else st.session_state.learn_page
# UAT 4차: 질문 도우미가 사이드바 맨 아래에 있어 잘 안 보였습니다. 메뉴 바로 아래로 올립니다.
with st.sidebar:
    show_question_helper(locked=page in (MENU_PRE_QUIZ, MENU_ASSESSMENT))
show_study_controls(records)
if require_login and st.sidebar.button("로그아웃", type="tertiary"):
    st.session_state.role = None
    st.rerun()
scroll_to_top_if_requested()
# 모든 화면 맨 위에 있던 "합성 데이터 · 사후 분류 …" 줄은 처음 보는 말이 많아 쉬운 말로 바꿔 맨 아래로 옮깁니다 (UAT 4차).
data_notice = "교육용으로 만든 합성 데이터예요. 실제 설비 기준이 아니고, AI 예측은 참고용이에요."
if not sqlite_mode:
    data_notice = f"{source_label(data)} · 합성 사례 {len(course.cases)}건 · " + data_notice
if any(case["candidate_status"] == "후보" for case in course.journey_cases.values()):
    st.sidebar.caption("시험 모드 · 후보 사례 포함")

# ── 4. 화면 ──
try:
    if feedback := st.session_state.pop("checkpoint_feedback", None):
        st.success(f"정답이에요. {feedback}")
    SCREENS[page](course)
finally:
    if not st.session_state.study_view_records:
        save_progress(records)

st.divider()
st.caption("ROLL WATCH · 압파(압연의 파트너) 교육 플랫폼")
st.caption(data_notice)
st.caption(
    "출처: [철강 제조 흐름 (포스코 뉴스룸)](https://newsroom.posco.com/en/factories-produce-steel-smart-way/) · "
    "[산세 설비 (Primetals Technologies)](https://www.primetals.com/en/portfolio/solutions/processing/pickling-lines/) · "
    "[연속식 냉간압연 (Primetals Technologies)](https://www.primetals.com/en/portfolio/solutions/cold-rolling/tandem-cold-mill/) · "
    "[TCM 합성 데이터 및 변수 정의 (Zenodo, CC BY 4.0)](https://zenodo.org/records/11469702)"
)
