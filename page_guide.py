"""길라잡이: 캐릭터 말풍선으로 지금 화면에서 할 일과 다음 메뉴가 열리는 조건을 알려 줍니다 (UAT 4차, 12/14 캐릭터로 변경).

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
        ("코일 하나를 골라 **A 코일 선택 → B 공정 탐색 → C 정상 비교 → D 교육 자료 → E 문항 제출** 순서로 따라가요.",
         "선택 학습이라 건너뛰고 이상 사례 분석으로 가도 돼요."),
        "이상 사례 분석은 이미 열려 있어요.",
    ),
    MENU_ANALYSIS: (
        ("예시로 숫자 읽는 법을 먼저 봐요.",
         "새 코일에서 관측값과 정상 참고값을 비교하고 저장해요."),
        "비교를 한 번 저장하면 대응 훈련이 열려요.",
    ),
    MENU_TRAINING: (
        ("판단 연습 4건(전동기, 베어링, 작업 롤, 압하율)에서 **스탠드와 변수를 바꿔 가며** 차이 나는 곳을 찾고 예비 판단을 저장해요.",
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


# 길라잡이 캐릭터가 할 일마다 가리킬 화면 위치. PAGE_GUIDES의 할 일 순서와 같고, 마지막은 '다음 메뉴 여는 조건'입니다.
# "선택자|글자"는 선택자에 맞는 것 중 그 글자가 들어 있는 첫 요소를 가리킵니다. 못 찾으면 다음 후보를 봅니다.
MAIN = '[data-testid="stMain"]'
NEXT_MENU = '.st-key-learning_navigation button:disabled'
# 3D·공정 그림 컴포넌트. 버전에 따라 iframe이 아니라 이 상자 안에 그려집니다.
VIEWER = f'{MAIN} [data-testid="stBidiComponentIsolated"]'
NEXT_BUTTON = f"{MAIN} button|다음 ·"
GUIDE_TARGETS = {
    MENU_PREVIEW: ((".st-key-factory_mill_view", ".st-key-cold_rolling_preview", VIEWER, f"{MAIN} iframe"),
                   (".st-key-factory_mill_view", ".st-key-cold_rolling_preview", VIEWER, f"{MAIN} iframe")),
    MENU_PRE_QUIZ: ((".st-key-course_quiz_sheet", ".st-key-course_quiz"),
                    (".st-key-course_quiz_actions", ".st-key-course_quiz")),
    MENU_NORMAL: ((".st-key-normal_process_layout", VIEWER, f"{MAIN} iframe"),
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


SIDEBAR_MENU = '[data-testid="stSidebar"] button'
JOURNEY_SKIP = {"html": "A~E는 <b>선택 학습</b>이에요. 건너뛰고 <b>이상 사례 분석</b>으로 가도 수료에 문제없어요.",
                "targets": [f"{SIDEBAR_MENU}|이상 사례 분석"]}
# A~E 코일 학습은 한 화면 안에 다섯 단계가 있어, 지금 단계(journey_step 0~4)에 맞는 말풍선을 보여 줍니다.
JOURNEY_STEPS = (
    ("A 코일 선택", (
        ("A~E는 코일 하나를 골라 <b>A 코일 선택 → B 공정 탐색 → C 정상 비교 → D 교육 자료 → E 문항 제출</b> "
         "순서로 따라가는 학습이에요.", [".journey-steps"]),
        ("처음이라면 <b>정상 코일로 따라가기</b>를 골라요. 익숙해지면 <b>내 판단부터 연습하기</b>도 해 봐요.",
         [".st-key-journey_route", ".st-key-journey_routes"]),
        ("<b>이 코일로 시작 →</b>을 누르면 B 공정 탐색으로 넘어가요.", [f"{MAIN} button|이 코일로 시작"]),
    )),
    ("B 공정 탐색", (
        ("그림에서 <b>S1 → S5</b>를 차례로 눌러요. 스탠드는 압연기 한 대예요.", [VIEWER, f"{MAIN} iframe"]),
        ("수치를 바꿔 가며 표와 그래프로 그 스탠드의 값을 확인해요.", [".st-key-journey_readings"]),
        ("<b>정상 범위와 비교하기 →</b>를 누르면 C 정상 비교로 넘어가요.", [".st-key-journey_forward_1"]),
    )),
    ("C 정상 비교", (
        ("스탠드와 수치를 골라요. <b>띠는 정상 범위</b>, <b>점은 이 코일의 관측값</b>이에요.",
         [f'{MAIN} [data-testid="stSelectbox"]']),
        ("점이 띠 밖이면 이상을 의심해요. 판단 연습 코일은 <b>예비 판단을 저장</b>해야 AI 예측이 열려요.",
         [f"{MAIN} button|예비 판단 저장", ".st-key-journey_ai"]),
        ("<b>교육 자료 확인하기 →</b>로 D 단계로 넘어가요.", [".st-key-journey_forward_2"]),
    )),
    ("D 교육 자료", (
        ("이 코일과 연결된 교육 자료를 읽고, 앞에서 본 수치와 징후를 연결해 봐요.",
         [f'{MAIN} [data-testid="stExpander"]', f'{MAIN} [data-testid="stAlert"]']),
        ("<b>사례 문항 풀기 →</b>로 E 단계로 넘어가요.", [".st-key-journey_forward_3"]),
    )),
    ("E 문항 제출", (
        ("보기를 고르고 마지막에 <b>사례 답안 제출</b>을 누르면 정답과 해설이 열려요.",
         [f'{MAIN} [data-testid="stForm"]', f"{MAIN} button|다른 코일 선택"]),
        ("다른 코일을 더 보거나 <b>이상 사례 분석</b>으로 넘어가요.",
         [".st-key-journey_next_card", f"{SIDEBAR_MENU}|이상 사례 분석"]),
    )),
)


def journey_mascot(step):
    """A~E 단계(0~4)의 이름과 말풍선 단계."""
    name, items = JOURNEY_STEPS[max(0, min(step, len(JOURNEY_STEPS) - 1))]
    steps = [{"html": text, "targets": targets} for text, targets in items]
    return name, steps + ([JOURNEY_SKIP] if step == 0 else [])


def mascot_steps(page):
    """길라잡이 말풍선 단계: [{"html": 글, "targets": [선택자…]}]."""
    tasks, unlock = PAGE_GUIDES[page]
    targets = GUIDE_TARGETS.get(page, ())
    steps = [{"html": _inline(task), "targets": list(targets[i]) if i < len(targets) else []}
             for i, task in enumerate(tasks)]
    if unlock:
        # 본문의 '다음 · ○○' 버튼을 먼저 가리키고, 없으면 사이드바의 잠긴 메뉴,
        # 그것도 없으면(메뉴가 이미 다 열린 경우) 바로 앞 할 일의 위치를 가리킵니다.
        fallback = list(targets[-1]) if targets else []
        steps.append({"html": "다음 메뉴는 이렇게 열려요. " + _inline(unlock),
                      "targets": [NEXT_BUTTON, NEXT_MENU, *fallback]})
    return steps


def show_mascot(page):
    if page not in PAGE_GUIDES:
        return
    title, steps = page, mascot_steps(page)
    if page == MENU_JOURNEY:
        state = st.session_state
        step = state.get("journey_step", 0) if state.get("journey_case_id") else 0
        stage, steps = journey_mascot(step)
        title = f"{page} · {stage}"
    data = json.dumps({"page": title, "steps": steps}, ensure_ascii=False)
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
    """화면별 할 일을 캐릭터 말풍선으로 안내합니다(예전 사이드바 글 상자는 12/14에 뺐습니다).
    사이드바 안의 st.html은 스크립트를 실행하지 않아 본문 쪽에 그립니다. 화면에 차지하는 자리는 없습니다."""
    show_mascot(page)
