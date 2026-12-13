"""학습 앞부분 화면: 미리보기, 사전 문항, 정상 공정 이해, 공정 용어 사전, A~E 코일 학습."""
import streamlit as st

import case_journey
import process_lab
from coil_views import graph, show_coil, show_journey_diagram, stand_table
from course import MENU_ANALYSIS, MENU_GLOSSARY, MENU_JOURNEY, MENU_NORMAL
from course_quiz import show_course_quiz
from data_utils import VARIABLES, normal_progress
from learning import show_learning_goals
from mill_viewer import show_normal_mill_viewer
from study_session import remembered_selectbox
from study_tools import show_basic_terms, show_glossary


def show_preview(course):
    st.title("냉간압연 미리보기")
    # 공장 전경을 연 기록은 이번 실행을 시작할 때의 값으로 판단합니다.
    preview_opened = st.session_state.get("overview_zoomed", False)
    if course.journey_enabled:
        case_journey.show_preview_guide(course.after_preview)
    elif course.sqlite_mode:
        st.info("A~E 코일 학습은 확정 사례가 등록되면 열립니다.")
    if course.normals:
        process_lab.show_process_lab(next(iter(course.normals.values())))
    course.next_lesson(course.after_preview, check="preview", ready=preview_opened or not course.normals,
                       not_ready="‘냉간압연으로 이동’을 눌러 냉간압연 구역을 먼저 살펴보면 버튼이 켜져요.")


def show_pre_quiz(course):
    show_course_quiz("사전", course.pre_items, course.course_responses, course.records,
                     next_page=MENU_NORMAL, on_next=course.change_page)


def show_normal_checklist(progress):
    n_stands, n_vars = normal_progress(progress["stands"], progress["variables"])
    visited = set(progress["variables"])
    variables = []
    for key, (name, _) in VARIABLES.items():
        status = key in visited
        variables.append(
            f'<li data-checked="{str(status).lower()}" aria-label="{name} {"확인함" if status else "미확인"}">'
            f'<span aria-hidden="true">{"✓" if status else "○"}</span> {name}</li>'
        )
    summary = "기초 공정 탐색 완료" if n_stands == 5 and n_vars == 6 else "스탠드와 변수를 선택하면 자동으로 기록돼요."
    st.html(
        '<section class="normal-checklist" aria-labelledby="normal-checklist-title">'
        '<h2 id="normal-checklist-title">학습 체크리스트</h2>'
        '<div class="normal-checklist-progress">'
        f'<label>스탠드 확인 <strong>{n_stands}/5</strong><progress value="{n_stands}" max="5"></progress></label>'
        f'<label>수치 확인 <strong>{n_vars}/6</strong><progress value="{n_vars}" max="6"></progress></label>'
        '</div><ul aria-label="수치 확인 항목">' + "".join(variables) + '</ul>'
        f'<p>{summary}</p></section>'
    )


def show_normal(course):
    """코일별로 5개 위치와 6개 변수를 살펴본 기록을 남깁니다."""
    normals = course.normals
    st.title("정상 압연 공정부터 이해하기")
    st.write("냉간압연은 상온에 가까운 강판을 롤 사이로 통과시켜 **목표 두께까지 얇게 만드는** 공정입니다. "
             "코일 한 건으로 다섯 압연기를 지나는 과정을 살펴보세요.")
    with st.container(key="normal_process_layout"):
        lesson, checklist = st.columns([3, 1.1], gap="medium") if normals else (st.container(), None)
        with lesson:
            # 처음 들어올 때만 펼쳐 두고, 이 단계를 마친 뒤에는 접어서 화면을 짧게 합니다.
            first_time = not st.session_state.get("dashboard_checkpoints", {}).get("normal")
            with st.expander("교육 목표와 기본 용어", expanded=first_time):
                show_learning_goals()
                show_basic_terms()
            if not normals:
                st.info("지금은 정상 기준을 비교할 코일이 없습니다.")
                course.next_lesson(MENU_GLOSSARY)
                return
            normal_ids = list(normals)
            case_id = remembered_selectbox("정상 코일 선택", normal_ids, key="normal_case",
                                           format_func=lambda cid: f"정상 코일 {normal_ids.index(cid) + 1} · {cid}")
            case = normals[case_id]
            course.record_visit(case_id, "A", "B")
            stage = show_normal_mill_viewer(case)

            progress = st.session_state.learn.setdefault(case_id, {"stands": [], "variables": []})
            stand = stage if 1 <= stage <= 5 else None
            if stand is not None and stand not in progress["stands"]:
                progress["stands"].append(stand)
            # 표와 그래프를 탭으로 나눠 한 번에 보이는 양을 줄입니다. 체크리스트의 수치 6개는 그래프 탭에서 채웁니다.
            numbers, compare = st.tabs(("선택한 코일의 수치 읽기", "다섯 스탠드의 값 비교"))
            with numbers:
                show_coil(case)
                if stand is None:
                    st.caption("위 그림에서 S1~S5를 고르면 그 스탠드의 수치 표가 나와요.")
                else:
                    stand_table(case, stand)
            with compare:
                variable = st.selectbox("살펴볼 공정 변수", list(VARIABLES), key=f"var_{case_id}",
                                        format_func=lambda x: VARIABLES[x][0])
                if variable not in progress["variables"]:
                    progress["variables"].append(variable)
                graph(case, variable, stand, course.data["normal_p95"])
            n_stands, n_vars = normal_progress(progress["stands"], progress["variables"])
            done = n_stands == 5 and n_vars == 6
            course.next_lesson(MENU_GLOSSARY, check="normal", ready=done,
                               not_ready=f"학습 체크리스트를 채우면 버튼이 켜져요 · 스탠드 {n_stands}/5(그림에서 선택) "
                                         f"· 수치 {n_vars}/6('다섯 스탠드의 값 비교' 탭에서 선택)")
        with checklist.container(key="normal_process_checklist"):
            show_normal_checklist(progress)


def show_glossary_page(course):
    st.title("공정 용어 사전")
    st.write("용어를 검색하거나, 그림에서 소재와 설비가 어떻게 움직이는지 비교해 보세요.")
    show_glossary()
    course.next_lesson(MENU_JOURNEY if course.journey_enabled else MENU_ANALYSIS, check="glossary")
    if course.journey_enabled:
        # UAT(광우님): 확인 문제를 맞히면 5·6단계가 함께 열리는 것이 의도인지 헷갈린다는 의견이 있어 안내합니다.
        st.caption(f"‘{MENU_JOURNEY}’은 선택 학습이에요. 확인 문제를 맞히면 ‘{MENU_ANALYSIS}’도 함께 열려서 "
                   "바로 넘어가도 돼요.")


def show_journey(course):
    case_journey.show_case_journey(course.data, course.local_study, course.service_path,
                                   cases=course.journey_cases, show_coil=show_coil,
                                   show_diagram=show_journey_diagram,
                                   next_lesson=lambda: course.next_lesson(MENU_ANALYSIS))
