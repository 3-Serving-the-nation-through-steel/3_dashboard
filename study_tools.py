"""Glossary visuals, checkpoint questions, and local answers from learning material."""
import re

import streamlit as st

from data_utils import VARIABLES
from glossary import COMPARISON_TERMS, PROCESS_TERMS, VARIABLE_GUIDE
from process_lab import ROUTE


_FIGURES = """
<style>
.term-figure { display:flex; align-items:center; justify-content:center; gap:10px;
  min-height:84px; padding:10px 14px; margin:3px 0 9px; border-radius:10px;
  background:#eaf4fc; color:#154c71; font:700 .85rem system-ui,sans-serif; }
.term-figure i { display:block; flex:none; }
.term-figure .coil { width:47px; height:47px; border-radius:50%; border:2px solid #335e7b;
  background:repeating-radial-gradient(circle,#31587a 0 2px,#96b7ce 3px 6px); }
.term-figure .strip { width:48px; height:7px; background:#177cae; border-radius:4px; }
.term-figure .thin { height:4px; }
.term-figure .rolls { display:grid; gap:5px; justify-items:center; }
.term-figure .roll { width:23px; height:23px; border:2px solid #385b77; border-radius:50%; background:#aec8d9; }
.term-figure .bars { display:grid; gap:6px; }
.term-figure .bar { padding:4px 8px; min-width:124px; border-radius:4px; background:#176e9e; color:white; font-style:normal; }
.term-figure .ref { min-width:102px; width:fit-content; background:#526b7c; }
.term-figure .formula { background:white; padding:8px 11px; border-radius:7px; text-align:center; }
.term-figure .tag { padding:6px 8px; border-radius:6px; background:white; text-align:center; }
</style>
"""

_ROLLS = '<span class="rolls"><i class="roll"></i><i class="roll"></i></span>'
_VISO = {
    "코일과 스트립": '<i class="coil"></i><span>풀림 →</span><i class="strip"></i>',
    "스탠드와 작업 롤": '<i class="strip"></i>' + _ROLLS + '<i class="strip thin"></i>',
    "입측과 출측": '<span>입측 →</span>' + _ROLLS + '<span>→ 출측</span>',
    "장력": '<span>←</span><i class="strip"></i><span>→</span>',
    "압하율": '<span class="formula">2.00 mm → 1.50 mm<br>0.50 ÷ 2.00 = 25%</span>',
    "압연력": '<span>누름 ↓</span>' + _ROLLS + '<span>↑ 누름</span>',
    "롤 간격": _ROLLS + '<span>↕ 롤 사이의 틈</span>',
    "제품군 정상 참고값": '<span class="bars"><i class="bar">관측 110</i><i class="bar ref">참고 100</i></span><span>+10%</span>',
    "참고값 대비 편차": '<span class="formula">(110 − 100) ÷ 100 × 100<br>+10%</span>',
    "AI 예측과 원본 정답": '<span class="tag">AI<br>정상</span><span>≠</span><span class="tag">원본<br>이상</span><span>미탐</span>',
}

_VISUAL_TEXT = {
    "코일과 스트립": "감긴 코일을 풀면 띠 모양의 스트립이 됩니다.",
    "스탠드와 작업 롤": "강판이 위아래 작업 롤 사이를 지나며 얇아집니다.",
    "입측과 출측": "강판은 롤 왼쪽 입측으로 들어와 오른쪽 출측으로 나갑니다.",
    "장력": "같은 강판을 길이 방향으로 서로 반대쪽에서 당깁니다.",
    "압하율": "2 mm에서 1.5 mm로 줄면 압하율은 25퍼센트입니다.",
    "압연력": "롤이 위아래에서 강판 쪽으로 누릅니다.",
    "롤 간격": "위아래 롤 사이의 틈입니다.",
    "제품군 정상 참고값": "관측값 110은 정상 참고값 100보다 10퍼센트 높습니다.",
    "참고값 대비 편차": "관측값 110에서 참고값 100을 빼고 참고값으로 나누면 10퍼센트입니다.",
    "AI 예측과 원본 정답": "원본에 이상이 있는데 AI가 정상으로 분류하면 미탐입니다.",
}


def _term_card(term, text, detail=None):
    with st.container(border=True):
        st.markdown(f"#### {term}")
        if term in _VISO:
            st.html(f'{_FIGURES}<div class="term-figure" role="img" aria-label="{_VISUAL_TEXT[term]}">{_VISO[term]}</div>')
        st.write(text)
        if detail:
            st.caption(detail)


def show_glossary():
    query = st.text_input("용어 검색", placeholder="예: 장력, 압하율, 오탐").strip()
    groups = [
        ("공정·소재", [(term, text, None) for term, text in PROCESS_TERMS.items()]),
        ("스탠드 변수", [
            (name, VARIABLE_GUIDE[key][0], unit + " · " + VARIABLE_GUIDE[key][2])
            for key, (name, unit) in VARIABLES.items()
        ]),
        ("정상 비교·AI", [(term, text, None) for term, text in COMPARISON_TERMS.items()]),
    ]
    if query:
        matches = [entry for _, entries in groups for entry in entries if query.lower() in " ".join(part or "" for part in entry).lower()]
        if not matches:
            st.info("일치하는 용어를 찾지 못했습니다.")
        for term, text, detail in matches:
            _term_card(term, text, detail)
        return
    for tab, (_, entries) in zip(st.tabs([name for name, _ in groups]), groups):
        with tab:
            columns = st.columns(2)
            for index, (term, text, detail) in enumerate(entries):
                with columns[index % 2]:
                    _term_card(term, text, detail)


def checkpoint(key, question, options, correct, explanation):
    cleared = st.session_state.setdefault("dashboard_checkpoints", {})
    with st.container(border=True):
        st.markdown("**한 문항으로 확인하기**")
        if cleared.get(key):
            st.success(f"확인 완료 · {explanation}")
            return True
        with st.form(f"checkpoint_{key}"):
            response = st.radio(question, options, index=None)
            submitted = st.form_submit_button("정답 확인")
        if submitted:
            if response == correct:
                cleared[key] = True
                st.rerun()
            st.warning("위의 그림과 설명을 확인하고 다시 선택해 보세요.")
    return False


_QUESTION_TOPICS = (
    (("장력", "당기는힘"), "장력", PROCESS_TERMS["장력"]),
    (("압연력", "누르는힘"), "압연력", VARIABLE_GUIDE["force"][0]),
    (("압하율", "감소율", "얼마나얇"), "압하율", "스탠드 입측 두께에서 출측 두께를 뺀 뒤 입측 두께로 나눕니다. 2.00 mm에서 1.50 mm가 되면 25%입니다."),
    (("작업롤", "지지롤", "스탠드", "압연기", "롤이"), "스탠드와 작업 롤", PROCESS_TERMS["스탠드와 작업 롤"]),
    (("코일", "스트립", "권취"), "코일과 스트립", PROCESS_TERMS["코일과 스트립"]),
    (("입측", "출측"), "입측과 출측", PROCESS_TERMS["입측과 출측"]),
    (("토크",), "토크", VARIABLE_GUIDE["torque"][0]),
    (("모터동력", "전동기"), "모터 동력", VARIABLE_GUIDE["motor_power"][0]),
    (("롤간격",), "롤 간격", VARIABLE_GUIDE["gap"][0]),
    (("롤속도",), "롤 속도", VARIABLE_GUIDE["roll_speed"][0]),
    (("항복강도",), "항복강도", PROCESS_TERMS["항복강도"]),
    (("정상참고값", "제품군", "정상기준"), "제품군 정상 참고값", COMPARISON_TERMS["제품군 정상 참고값"]),
    (("편차",), "참고값 대비 편차", COMPARISON_TERMS["참고값 대비 편차"]),
    (("오탐", "미탐", "정탐", "정상일치"), "정탐·오탐·미탐·정상 일치", COMPARISON_TERMS["정탐·오탐·미탐·정상 일치"]),
    (("ai", "원본정답", "원본라벨"), "AI 예측과 원본 정답", COMPARISON_TERMS["AI 예측과 원본 정답"]),
    *(( (name,), name, description) for _, name, _, description in ROUTE),
)


def _answer_terms(question):
    keyword_text = re.sub(r"[^a-z0-9가-힣]", "", question.lower())
    return [(title, answer) for aliases, title, answer in _QUESTION_TOPICS if any(alias in keyword_text for alias in aliases)][:3]


def show_question_helper():
    with st.expander("공정 질문 도우미"):
        st.caption("내장 학습 자료에서 질문에 맞는 설명을 찾아드립니다.")
        with st.form("process_question", clear_on_submit=True):
            question = st.text_input("냉간압연이나 공정 용어에 대해 물어보세요", placeholder="예: 장력과 압연력은 어떻게 다른가요?", max_chars=200)
            ask = st.form_submit_button("질문하기")
        if ask and question.strip():
            st.session_state.process_question_latest = question.strip()
        latest = st.session_state.get("process_question_latest")
        if latest:
            with st.chat_message("user"):
                st.text(latest)
            with st.chat_message("assistant"):
                matches = _answer_terms(latest)
                if not matches:
                    st.write("관련 설명을 찾지 못했습니다. 산세, 스트립, 압하율, 장력, 오탐처럼 공정 용어를 포함해 다시 질문해 보세요.")
                for title, answer in matches:
                    st.markdown(f"**{title}**")
                    st.write(answer)
                if matches:
                    st.caption("답변 근거 · ROLL WATCH 미리보기 및 공정 용어 사전")
