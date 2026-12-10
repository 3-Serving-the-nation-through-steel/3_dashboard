"""사전·사후 문항의 풀이, 제출, 비교 화면."""

from html import escape
from random import Random
import re
from time import monotonic

import streamlit as st

from records_db import RecordsError
from study_session import save_progress
from app_logging import get_logger

logger = get_logger("course_quiz")


_HIGHLIGHTS = re.compile(r"(Stand\s+[1-5]\b)|(?<![\w.])[+\-−]?\d+(?:\.\d+)?(?:%|배|\s?mm)?")
_OPTION_NUMBERS = "①②③④⑤⑥⑦⑧⑨⑩"
_RESPONSES_TTL = 30


def load_course_responses(records):
    now = monotonic()
    cached = st.session_state.get("_course_quiz_responses")
    if cached is not None and now - cached[0] < _RESPONSES_TTL:
        return cached[1]
    try:
        responses = records.course_quiz_responses()
    except RecordsError:
        logger.exception("사전·사후 문항 응답 조회 실패")
        return None
    st.session_state._course_quiz_responses = (monotonic(), responses)
    return responses


def complete(items, responses):
    return bool(items and responses is not None and all(item["quiz_id"] in responses for item in items))


def _stem(question):
    parts = []
    cursor = 0
    for match in _HIGHLIGHTS.finditer(question):
        parts.append(escape(question[cursor:match.start()]))
        tone = "stand" if match.group(1) else "value"
        parts.append(f'<span class="course-quiz-{tone}">{escape(match.group())}</span>')
        cursor = match.end()
    parts.append(escape(question[cursor:]))
    return "".join(parts)


def _store_choice(kind, quiz_id, widget_key):
    drafts = st.session_state.setdefault("course_quiz_drafts", {})
    drafts.setdefault(kind, {})[str(quiz_id)] = st.session_state[widget_key]


def _question(item, number, kind, anchor, session_key, selected, locked, skipped):
    quiz_id = item["quiz_id"]
    widget_key = f"course_quiz_option_{quiz_id}"
    option_order = list(range(len(item["options"])))
    Random(f"{session_key}:{quiz_id}").shuffle(option_order)
    position = {index: i for i, index in enumerate(option_order)}
    with st.container(key=f"course_question_{quiz_id}"):
        status = ' <small>아직 답하지 않음</small>' if skipped else ""
        st.html(
            f'<h3 id="{anchor}-{number}" class="course-quiz-stem"><b>{number}.</b>'
            f'<span>{_stem(item["question"])}{status}</span></h3>'
        )
        st.radio(
            f"{number}번 문항", option_order, index=position.get(selected), label_visibility="collapsed",
            width="stretch", disabled=locked, key=widget_key,
            format_func=lambda i: f"{_OPTION_NUMBERS[position[i]]}  {item['options'][i]}",
            on_change=_store_choice, args=(kind, quiz_id, widget_key),
        )


@st.dialog("문항을 제출할까요?", on_dismiss="rerun")
def _confirm(kind, items, choices, records):
    st.write(f"{len(items)}문항에 모두 답했어요. 제출하면 답을 바꿀 수 없어요.")
    if kind == "사전":
        st.caption("정답과 해설은 사후 문항을 제출하면 함께 볼 수 있어요.")
    with st.container(horizontal=True, horizontal_alignment="right"):
        if st.button("다시 보기"):
            st.rerun()
        submit = st.button("제출하기", type="primary")
    if submit:
        try:
            records.save_quiz(items, choices)
        except RecordsError:
            logger.exception("%s 문항 답안 저장 실패 · 문항 %d개", kind, len(items))
            st.error("답안을 저장하지 못했어요. 잠시 뒤 다시 제출해 주세요.")
        else:
            st.session_state.pop("_course_quiz_responses", None)
            st.session_state.get("course_quiz_drafts", {}).pop(kind, None)
            st.session_state.scroll_to_page_top = True
            st.rerun()


def _saved_option(item, response):
    index = response.chosen_index if response is not None else None
    return item["options"][index] if index in range(len(item["options"])) else "응답 기록 없음"


def _review(items, pre_items, responses):
    pre_by_pair = {item["pair_no"]: item for item in pre_items}
    pre_complete = complete(pre_items, responses)
    before, after = st.columns(2)
    if pre_complete:
        before.metric("사전 정답 수", f"{sum(responses[item['quiz_id']].is_correct for item in pre_items)} / {len(pre_items)}")
    else:
        before.metric("사전 정답 수", "미제출")
    after.metric("사후 정답 수", f"{sum(responses[item['quiz_id']].is_correct for item in items)} / {len(items)}")
    st.subheader("문항별 답안과 해설")
    for number, item in enumerate(items, 1):
        pre = pre_by_pair.get(item["pair_no"])
        pre_answer = _saved_option(pre, responses.get(pre["quiz_id"])) if pre else "응답 기록 없음"
        post = responses[item["quiz_id"]]
        with st.container(border=True):
            st.html(f'<h3 class="course-quiz-stem"><b>{number}.</b><span>{_stem(item["question"])}</span></h3>')
            st.write(f"사전 내 답 · {pre_answer}")
            st.write(f"사후 내 답 · {_saved_option(item, post)}")
            st.write(f"정답 · {item['options'][item['answer_index']]}")
            st.caption(item["explanation"])


def _receipt(kind, items, responses, pre_items, next_page, on_next):
    saved_at = max(responses[item["quiz_id"]].answered_at for item in items)
    with st.container(border=True, key="course_quiz_receipt"):
        destination = (
            f'<div><dt>다음 단계</dt><dd>{escape(next_page)}</dd></div>' if next_page else ""
        )
        note = "<p>정답과 해설은 사후 문항을 제출하면 볼 수 있어요.</p>" if kind == "사전" else ""
        st.html(
            '<div class="course-quiz-receipt"><span aria-hidden="true">✓</span><h2>제출했습니다</h2>'
            f'{note}<dl><div><dt>답한 문항</dt><dd>{len(items)} / {len(items)}</dd></div>'
            f'<div><dt>제출 시각</dt><dd>{escape(saved_at[11:16])}</dd></div>{destination}</dl></div>'
        )
        if next_page:
            with st.container(horizontal=True, horizontal_alignment="center"):
                st.button(f"다음 · {next_page}", type="primary", on_click=on_next, args=(next_page,))
    if kind == "사후":
        _review(items, pre_items, responses)


def show_course_quiz(kind, items, responses, records, *, pre_items=(), next_page=None, on_next=None):
    anchor = "course-pre" if kind == "사전" else "course-post"
    with st.container(key="course_quiz"):
        if kind == "사전":
            st.title("사전 문항")
        else:
            st.subheader("사후 문항")
        if responses is None:
            st.error("학습 기록을 불러오지 못했어요. 잠시 뒤 다시 열어 주세요.")
            return
        if not items:
            st.info("공개된 문항이 아직 없어요.")
            return
        if complete(items, responses):
            _receipt(kind, items, responses, pre_items, next_page, on_next)
            return

        st.caption("정답과 해설은 사후 문항 제출 뒤에 공개돼요. 풀이 중 나갔다가 학습 코드로 이어갈 수 있어요.")
        draft = st.session_state.get("course_quiz_drafts", {}).get(kind, {})
        choices = [
            responses[item["quiz_id"]].chosen_index if item["quiz_id"] in responses else draft.get(str(item["quiz_id"]))
            for item in items
        ]
        missing = [number for number, choice in enumerate(choices, 1) if choice is None]
        answered = len(items) - len(missing)
        last_answered = max((n for n, value in enumerate(choices, 1) if value is not None), default=0)
        links = "".join(
            f'<a href="#{anchor}-{n}" data-answered="{str(choice is not None).lower()}" '
            f'aria-label="{n}번 {"답함" if choice is not None else "미응답"}">{n}</a>'
            for n, choice in enumerate(choices, 1)
        )
        st.html(
            '<nav class="course-quiz-progress" aria-label="문항 진행률">'
            f'<strong>{answered} / {len(items)} 답함</strong>'
            f'<progress value="{answered}" max="{len(items)}" aria-label="답한 문항 수"></progress>'
            f'<div>{links}</div></nav>'
        )
        with st.container(border=True, key="course_quiz_sheet"):
            st.html(
                f'<header class="course-quiz-heading"><span>{kind} 문항 1~{len(items)}번</span>'
                '<strong>냉간압연 공정 데이터 해석</strong></header>'
            )
            columns = st.columns(2, gap="large")
            split = (len(items) + 1) // 2
            for number, (item, selected) in enumerate(zip(items, choices, strict=True), 1):
                with columns[number > split]:
                    _question(
                        item, number, kind, anchor, records.session_key, selected,
                        item["quiz_id"] in responses, selected is None and number < last_answered,
                    )
        with st.container(border=True, key="course_quiz_actions"):
            if missing:
                remaining = " ".join(f'<a href="#{anchor}-{n}">{n}번</a>' for n in missing)
                st.html(f'<p class="course-quiz-missing">아직 답하지 않은 문항 {len(missing)}개 · {remaining}</p>')
            with st.container(horizontal=True, horizontal_alignment="right"):
                if st.button("임시 저장", key=f"course_quiz_save_{anchor}") and save_progress(records):
                    st.toast("답안을 임시 저장했어요.")
                if st.button("제출하기", type="primary", disabled=bool(missing), key=f"course_quiz_submit_{anchor}"):
                    _confirm(kind, items, choices, records)
