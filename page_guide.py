"""길라잡이: 사이드바에 지금 화면에서 할 일과 다음 메뉴가 열리는 조건을 보여 줍니다 (UAT 4차).

AI 없이 정해진 글로 안내하므로 API 키가 필요 없습니다. 메뉴 이름은 course.py의 MENU_* 와 같아야 합니다.
"""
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
         "저장한 뒤 AI 예측과 원본 라벨을 비교해요."),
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
