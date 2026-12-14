"""길라잡이: 사이드바에 지금 화면에서 할 일과 다음 메뉴가 열리는 조건을 보여 줍니다 (UAT 4차).

AI 없이 정해진 글로 안내하므로 API 키가 필요 없습니다. 메뉴 이름은 course.py의 MENU_* 와 같아야 합니다.
"""
import base64
from functools import cache
from html import escape
import json
from pathlib import Path
import re

import streamlit as st

from course import (
    MENU_ANALYSIS, MENU_ASSESSMENT, MENU_GLOSSARY, MENU_JOURNEY, MENU_NORMAL, MENU_PRE_QUIZ, MENU_PREVIEW,
    MENU_RESULTS, MENU_TRAINING,
)

# 메뉴: (이 화면에서 할 일 목록, 다음 메뉴가 열리는 조건)
PAGE_GUIDES = {
    MENU_PREVIEW: (
        ("제철소 3D 모형에서 **냉간압연으로 이동**을 눌러요.",
         "**▶ 공정 재생**으로 강판이 얇아지는 과정을 봐요."),
        "‘다음’ 버튼을 누르고 확인 문제를 맞히면 다음 메뉴가 열려요.",
    ),
    MENU_PRE_QUIZ: (
        ("배우기 전에 지금 아는 만큼 답해요.",
         "점수에는 들어가지 않고, 나중에 사후 문항과 비교해요."),
        "모든 문항을 제출하면 다음 메뉴가 열려요.",
    ),
    MENU_NORMAL: (
        ("3D 그림에서 **S1~S5**를 하나씩 눌러요.",
         "**‘다섯 스탠드의 값 비교’** 탭에서 수치 6가지를 골라 봐요."),
        "체크리스트를 스탠드 5/5, 수치 6/6까지 채우고 확인 문제를 맞히면 열려요.",
    ),
    MENU_GLOSSARY: (
        ("모르는 말을 검색하거나 탭에서 찾아봐요.",
         "그림과 예시로 압하율, 장력 같은 말을 익혀요."),
        "확인 문제를 맞히면 A~E 코일 학습(선택)과 이상 사례 분석이 함께 열려요.",
    ),
    MENU_JOURNEY: (
        ("코일 하나를 골라 A부터 E까지 차례로 따라가요.",
         "선택 학습이라 건너뛰고 이상 사례 분석으로 가도 돼요."),
        "이상 사례 분석은 이미 열려 있어요.",
    ),
    MENU_ANALYSIS: (
        ("예시로 숫자 읽는 법을 먼저 봐요.",
         "새 코일에서 관측값과 정상 참고값을 비교하고 저장해요."),
        "비교를 한 번 저장하면 대응 훈련이 열려요.",
    ),
    MENU_TRAINING: (
        ("판단 연습 4건(전동기, 베어링, 작업 롤, 압하율)에 예비 판단을 저장해요.",
         "저장한 뒤 AI 예측과 원본 정답을 비교해요."),
        "예비 판단을 하나 저장하면 학습 평가가 열려요. 사례 문항은 4건을 모두 저장해야 열려요.",
    ),
    MENU_ASSESSMENT: (
        ("**사후 문항 → 사례 문항 → 종합 평가** 순서로 풀어요.",),
        "3단계를 모두 마치면 학습 결과에서 수료 판정을 볼 수 있어요.",
    ),
    MENU_RESULTS: (
        ("수료 판정과 학습 활동을 확인해요.",
         "학습 코드를 보관하면 나중에 기록을 다시 볼 수 있어요."),
        None,
    ),
}


PAGES_WITH_TASK_BOX = {MENU_PREVIEW, MENU_JOURNEY}

# 길라잡이 캐릭터가 할 일마다 가리킬 화면 위치. PAGE_GUIDES의 할 일 순서와 같고, 마지막은 '다음 메뉴 여는 조건'입니다.
# "선택자|글자"는 선택자에 맞는 것 중 그 글자가 들어 있는 첫 요소를 가리킵니다. 못 찾으면 다음 후보를 봅니다.
MAIN = '[data-testid="stMain"]'
NEXT_MENU = '.st-key-learning_navigation button:disabled'
NEXT_BUTTON = f"{MAIN} button|다음 ·"
GUIDE_TARGETS = {
    MENU_PREVIEW: ((".st-key-cold_rolling_preview", f"{MAIN} iframe"),
                   (".st-key-cold_rolling_preview", f"{MAIN} iframe")),
    MENU_PRE_QUIZ: ((".st-key-course_quiz_sheet", ".st-key-course_quiz"),
                    (".st-key-course_quiz_actions", ".st-key-course_quiz")),
    MENU_NORMAL: ((".st-key-normal_process_layout", f"{MAIN} iframe"),
                  ('[role="tab"]|다섯 스탠드', ".st-key-normal_process_checklist")),
    MENU_GLOSSARY: ((f'{MAIN} [data-testid="stTextInput"]',),
                    (f'{MAIN} [role="tablist"]',)),
    MENU_JOURNEY: ((".journey-guide", ".st-key-journey_candidate"),
                   (".st-key-journey_route", ".st-key-coil_journey")),
    MENU_ANALYSIS: ((f"{MAIN} details|예시", f"{MAIN} h1"),
                    (".st-key-analysis_id", f'{MAIN} [data-testid="stForm"]')),
    MENU_TRAINING: ((".st-key-judgment_case",),
                    (f'{MAIN} [data-testid="stForm"]', ".st-key-judgment_case")),
    MENU_ASSESSMENT: ((".st-key-course_quiz", ".st-key-completion_result", f"{MAIN} h1"),),
    MENU_RESULTS: ((".st-key-completion_result",),
                   (".st-key-sidebar_study_records", '[data-testid="stSidebar"] code')),
}
_MASCOT = Path(__file__).with_name("guide_mascot.html")


def _inline(text):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(text))


def mascot_steps(page):
    """길라잡이 말풍선 단계: [{"html": 글, "targets": [선택자…]}]."""
    tasks, unlock = PAGE_GUIDES[page]
    targets = GUIDE_TARGETS.get(page, ())
    steps = [{"html": _inline(task), "targets": list(targets[i]) if i < len(targets) else []}
             for i, task in enumerate(tasks)]
    if unlock:
        # 본문의 '다음 · ○○' 버튼을 먼저 가리키고, 없으면 사이드바의 잠긴 메뉴를 가리킵니다.
        steps.append({"html": "다음 메뉴는 이렇게 열려요. " + _inline(unlock), "targets": [NEXT_BUTTON, NEXT_MENU]})
    return steps


def show_mascot(page):
    if page not in PAGE_GUIDES:
        return
    data = json.dumps({"page": page, "steps": mascot_steps(page)}, ensure_ascii=False)
    st.html(mascot_html(data), unsafe_allow_javascript=True)


@cache
def _pose_uri(name):
    raw = _MASCOT.with_name("mascot").joinpath(f"{name}.webp").read_bytes()
    return "data:image/webp;base64," + base64.b64encode(raw).decode("ascii")


def mascot_html(data):
    """Streamlit의 HTML 정리기(DOMPurify)는 script 글 안에 '<div'처럼 태그 모양 글자가 있으면 script를 통째로 지웁니다.
    그래서 script 안의 '<'를 자바스크립트 문자열 표기 '\\x3c'로 바꿔 넣습니다(실행 결과는 같음)."""
    text = _MASCOT.read_text(encoding="utf-8").replace("__GUIDE_DATA__", data)
    for name in ("wave", "point", "done"):
        text = text.replace(f"__POSE_{name.upper()}__", _pose_uri(name))
    start, end = text.index("<script>") + len("<script>"), text.rindex("</script>")
    return text[:start] + re.sub(r"<(?=[/\w!])", r"\\x3c", text[start:end]) + text[end:]


def show_page_guide(page):
    guide = PAGE_GUIDES.get(page)
    if guide is None:
        return
    tasks, unlock = guide
    with st.sidebar.container(border=True, key="page_guide"):
        st.markdown(f"**길라잡이 · {page}**")
        # 본문에 '지금 할 일' 상자가 있는 화면은 같은 말을 되풀이하지 않고 여는 조건만 보여 줍니다.
        if page not in PAGES_WITH_TASK_BOX:
            st.markdown("\n".join(f"- {task}" for task in tasks))
        if unlock:
            st.caption(unlock)
    # 사이드바 안의 st.html은 스크립트를 실행하지 않아 본문 쪽에 그립니다. 화면에 차지하는 자리는 없습니다.
    show_mascot(page)
