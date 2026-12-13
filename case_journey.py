"""A–E learning screens linked by the selected service-db case."""
from learner_text import material_body, material_title, plain
from html import escape
from math import isfinite
import sqlite3

import altair as alt
import pandas as pd
import streamlit as st

from chart_cache import frame_key, show_chart
from data_utils import AI_NOTE, AI_SCORE_HELP, CLASS_NAMES, SITE_NOTE, VARIABLES, josa, label_names
from db_bridge import case_materials, nearby_observations
from glossary import PROCESS_STAGES, VARIABLE_GUIDE
from records_db import RecordsError
from study_session import format_code, record_case_visit
from app_logging import get_logger

logger = get_logger("case_journey")


STEPS = ("코일 선택", "공정 탐색", "정상 비교", "교육 자료", "문항 제출")
FAULTS = {"전동기": "Electric", "베어링": "Bearing", "작업 롤": "WorkRoll", "압하율": "Reduction"}
# B·C 단계를 처음 열 때 보여 줄 스탠드와 수치. 모든 코일이 같아야 정답 변수를 미리 드러내지 않습니다.
JOURNEY_START = (1, "reduction")


_GUIDE_STYLE = """
<style>
.journey-guide { position:relative; padding:12px 15px 13px; margin:8px 0 2px;
    border:1px solid #4b998c; border-radius:11px; background:var(--rw-active); color:var(--rw-ink); }
.journey-guide::before { content:''; position:absolute; width:10px; height:10px; left:20px; top:-6px;
    background:inherit; border-top:1px solid #4b998c; border-left:1px solid #4b998c; transform:rotate(45deg); }
.journey-guide-label { font-size:.72rem; font-weight:750; letter-spacing:.02em; color:var(--rw-accent); }
.journey-guide > strong { display:block; margin:2px 0 3px; font-size:1rem; }
.journey-guide p { color:var(--rw-muted); line-height:1.5; font-size:.86rem; margin:0; }
.journey-guide p strong { color:var(--rw-ink); }
</style>
"""


def _step_indicator(step):
    items = []
    for index, label in enumerate(STEPS):
        current = ' aria-current="step"' if index == step else ""
        items.append(
            f'<li{current}><span class="journey-step-letter">{chr(65 + index)}</span>'
            f' <span class="journey-step-name">{escape(label)}</span></li>'
        )
    st.html('<ol class="journey-steps" aria-label="학습 순서">' + "".join(items) + "</ol>")


def _show_guide(title, detail):
    detail_html = "".join(
        f"<strong>{part}</strong>" if index % 2 else part
        for index, part in enumerate(escape(detail).split("**"))
    )
    st.html(
        _GUIDE_STYLE + '<aside class="journey-guide" aria-label="지금 할 일">'
        f'<div class="journey-guide-label">지금 할 일</div><strong>{escape(title)}</strong>'
        f'<p>{detail_html}</p></aside>'
    )


def show_preview_guide(next_page="정상 공정 이해"):
    _show_guide(
        "공장 전경에서 냉간압연 구역을 찾아보세요.",
        "**‘냉간압연으로 이동’**을 눌러 강판이 얇아지는 과정을 살펴보세요. "
        f"그다음 **{josa(f'‘다음 · {next_page}’', '을', '를')}** 누르면 확인 문제가 열립니다.",
    )


def _go(step):
    st.session_state.journey_step = step
    st.session_state.scroll_to_page_top = True
    st.rerun()


def _intro(title, instruction):
    st.subheader(title)
    st.markdown(instruction)


def _buttons(step, next_label=None):
    with st.container(horizontal=True, horizontal_alignment="distribute"):
        if st.button("← 이전 단계", key=f"journey_back_{step}"):
            _go(step - 1)
        if next_label and st.button(next_label, type="primary", key=f"journey_forward_{step}"):
            _go(step + 1)


def _choose_other_case(cases):
    modes = {case["hide_ai_first"] for case in cases.values()}
    mode = st.radio("학습 방식", sorted(modes), format_func=lambda guided: "판단 연습" if guided else "일반 학습",
                    horizontal=True, key="journey_mode")
    candidates = {case_id: case for case_id, case in cases.items()
                  if case["hide_ai_first"] == mode}
    dataset = st.selectbox("데이터셋", sorted({case["dataset_id"] for case in candidates.values()}),
                           format_func=lambda n: f"Dataset {n}", key="journey_dataset")
    products = sorted({case["product_id"] for case in candidates.values() if case["dataset_id"] == dataset})
    product = st.selectbox("제품군", ["전체", *products], key="journey_product")
    choices = [case for case in candidates.values() if case["dataset_id"] == dataset
               and (product == "전체" or case["product_id"] == product)]
    preview_count = sum(case["candidate_status"] == "후보" for case in choices)
    if preview_count:
        st.caption(f"학습 사례 {len(choices)}건 · 시험용 후보 {preview_count}건")
    else:
        st.caption(f"확정 사례 {len(choices)}건")
    return st.selectbox("학습할 코일", [case["id"] for case in choices], index=None, key="journey_candidate")


def _choose_case(cases, local, all_quiz):
    _intro("학습할 코일을 고르세요", "처음이라면 **정상 코일로 따라가기**에서 시작해 공정과 정상 범위를 익혀 보세요."
           if any(case["kind"] == "Normal" and not case["hide_ai_first"] for case in cases.values())
           else "코일을 고르면 공정 탐색부터 시작합니다.")
    if not cases:
        st.info("지금 시작할 수 있는 코일이 없습니다.")
        return

    quiz_cases = {item["case_id"] for item in all_quiz}
    routes = {}
    normal = min(
        (case for case in cases.values() if not case["hide_ai_first"]),
        key=lambda case: (case["kind"] != "Normal", case["id"] not in quiz_cases, not case["has_full_baseline"]),
        default=None,
    )
    if normal:
        title = "정상 코일로 따라가기" if normal["kind"] == "Normal" else "코일 따라가기"
        routes[normal["id"]] = f"**{title}** · {normal['id']}\n\n스탠드 순서와 정상 범위를 확인해요."
    practice = min(
        (case for case in cases.values() if case["hide_ai_first"]),
        key=lambda case: (case["id"] not in quiz_cases, not case["has_full_baseline"]),
        default=None,
    )
    if practice:
        routes[practice["id"]] = f"**내 판단부터 연습하기** · {practice['id']}\n\n내 판단을 저장한 뒤 AI 예측을 확인해요."
    if len(routes) < len(cases):
        routes[""] = "**다른 코일 고르기**"
    with st.container(key="journey_routes"):
        selected = st.radio("학습 경로", list(routes), format_func=routes.__getitem__, label_visibility="collapsed",
                            key="journey_route", width="stretch")
    case_id = _choose_other_case(cases) if selected == "" else selected
    if case_id and cases[case_id]["candidate_status"] == "후보":
        st.caption(f"{case_id} · 시험용 후보")
    start = st.button("이 코일로 시작 →", type="primary", disabled=case_id is None)

    local.prefetch("profile", "history", "quiz")
    profile = local.profile()
    with st.expander("별칭·학습 기록"):
        alias = st.text_input("별칭", value=profile[0] if profile else "", max_chars=30)
        if profile:
            rows = {}
            for learned_case, stage in local.journey_history():
                rows.setdefault(learned_case, []).append(stage)
            if rows:
                st.dataframe([{"코일": learned_case, "기록된 단계": " · ".join(stages)}
                              for learned_case, stages in rows.items()], hide_index=True)
            st.caption(f"저장된 DB 응답 {len(local.quiz_answers())}개")
    if start:
        local.start_case(alias.strip() or "ROLL WATCH 학습자", group=None, case_id=case_id)
        st.session_state.journey_case_id = case_id
        _go(1)


def _units(variable, value):
    scale, unit = {
        "reduction": (100, "%"), "force": (.000001, "MN"), "torque": (.001, "kN·m"),
        "tension_in": (.001, "kN"), "tension_out": (.001, "kN"),
        "work_roll_diam": (1, "mm"), "work_roll_mileage": (1, "원본 단위"),
    }.get(variable, (1, VARIABLES[variable][1] if variable in VARIABLES else ""))
    unit = unit or ""
    return (round(value * scale, 3) if value is not None else None), unit


def _cell(number):
    """표 칸에 넣을 글자. 값이 없으면 None 대신 빈칸으로 둡니다."""
    return "" if number is None else f"{number:,.2f}"


def _reading(number, unit):
    return f"{number:,.2f}{unit if unit == '%' else ' ' + unit}" if number is not None else "미제공"


def _show_stand_details(case, stand):
    st.markdown(f"**S{stand} 전체 관측 수치**")
    rows = [(variable, name, case["stands"][stand - 1][variable]["val"], case["stands"][stand - 1][variable]["ref"])
            for variable, (name, _) in VARIABLES.items()]
    equipment_names = {"tension_in": "앞 장력", "tension_out": "뒤 장력",
                       "work_roll_diam": "작업 롤 지름", "work_roll_mileage": "롤 주행거리"}
    rows += [(key, equipment_names[key], val, None) for key, val in case["physical"][stand - 1].items()]
    st.dataframe([{"변수": name, "관측값": _cell(_units(key, value)[0]), "정상 중앙값": _cell(_units(key, ref)[0]),
                   "단위": _units(key, value)[1]} for key, name, value, ref in rows], hide_index=True, width="stretch")
    st.caption("빈칸은 해당 수치가 제공되지 않았다는 뜻입니다.")


def _show_stand_chart(case, stand, variable, show_reference):
    name = VARIABLES[variable][0]
    values = [_units(variable, data[variable]["val"])[0] for data in case["stands"]]
    unit = _units(variable, None)[1]
    positions = [f"S{i}" for i in range(1, len(values) + 1)]
    if not any(value is not None for value in values):
        st.info(f"이 코일의 {name} 관측값이 없습니다.")
        return

    chart_data = pd.DataFrame({
        "stand": positions,
        "value": values,
        "reading": [_reading(value, unit) for value in values],
        "selected": [position == f"S{stand}" for position in positions],
    })
    if show_reference:
        references = [_units(variable, data[variable]["ref"])[0] for data in case["stands"]]
        chart_data["reference"] = references
        chart_data["reference_reading"] = [_reading(value, unit) for value in references]

    def build():
        chart = alt.Chart(chart_data).encode(
            x=alt.X("stand:N", scale=alt.Scale(domain=positions), axis=alt.Axis(labelAngle=0), title=None),
        )
        axis = {"title": unit, "axis": alt.Axis(tickCount=5), "scale": alt.Scale(zero=True)}
        selected = alt.datum.selected
        bars = chart.mark_bar(size=26, cornerRadiusEnd=3).encode(
            y=alt.Y("value:Q", **axis),
            color=alt.condition(selected, alt.value("#2db6a4"), alt.value("#758c9c")),
            stroke=alt.condition(selected, alt.value("#126e64"), alt.value("transparent")),
            tooltip=[alt.Tooltip("stand:N", title="스탠드"), alt.Tooltip("reading:N", title=name)],
        )
        if show_reference:
            markers = chart.mark_point(filled=True, fill="#ffffff", stroke="#455b68", size=82).encode(
                y=alt.Y("reference:Q", **axis),
                tooltip=[alt.Tooltip("stand:N", title="스탠드"),
                         alt.Tooltip("reference_reading:N", title="정상 중앙값")],
            )
            bars = bars + markers
        return bars.properties(height=160, description=f"다섯 스탠드의 {name} 관측값. S{stand} 위치가 강조됩니다.")

    show_chart(("stand", variable, stand, show_reference, frame_key(chart_data)), build, width="stretch")


def _explore(case, local, show_coil, show_diagram, focus):
    case_id = case["id"]
    record_case_visit(local, case_id, "B")
    _intro("그림에서 강판이 지나는 길을 따라가세요",
           "**스탠드는 압연기 한 대**예요. 그림에서 **S1 → S5**를 차례로 눌러 각 위치의 수치를 확인하세요.")
    first_stand, focus_variable = focus
    variable_key = f"var_journey_{case_id}"
    variable = st.session_state.get(variable_key, focus_variable)
    inspected_key = f"journey_inspected_stand_{case_id}"
    stage_key = f"stage_{case_id}"
    previous = st.session_state.get(inspected_key, first_stand)
    point = st.session_state.setdefault(stage_key, previous)
    stand = point if 1 <= point <= 5 else previous
    if stand != previous:
        st.session_state.pop(f"journey_c_stand_{case_id}", None)
    st.session_state[inspected_key] = stand

    show_diagram(case)
    label = f"S{point}" if 1 <= point <= 5 else ("입측" if point == 0 else "출측")
    st.caption(f"**{label}** · {PROCESS_STAGES[point][1]}")

    value, unit = _units(variable, case["stands"][stand - 1][variable]["val"])
    name = VARIABLES[variable][0]
    with st.container(border=True, key="journey_readings"):
        st.markdown(f"#### 다섯 스탠드의 {name}")
        st.markdown(f"**S{stand} 관측값 · {_reading(value, unit)}**")
        meaning = VARIABLE_GUIDE[variable][0].partition(". ")[0].rstrip(".")
        st.caption(f"{meaning}. 막대 하나는 이 코일이 스탠드 한 곳을 지날 때의 관측값입니다.")
        if point != stand:
            st.caption(f"그림은 {josa(label, '을', '를')} 보여주고, 그래프는 마지막으로 고른 S{stand} 위치를 강조합니다.")
        chart_panel = st.container()
        widget_key = f"journey_b_variable_{case_id}"

        def change_variable():
            st.session_state[variable_key] = st.session_state[widget_key]
            st.session_state.pop(f"journey_c_stand_{case_id}", None)

        variables = list(VARIABLES)
        st.selectbox("그래프에서 볼 수치", variables, index=variables.index(variable),
                     format_func=lambda key: VARIABLES[key][0], key=widget_key, on_change=change_variable)
        has_reference = any(data[variable]["ref"] is not None for data in case["stands"])
        show_reference = has_reference and st.checkbox("그래프에 정상 중앙값 함께 보기", key="journey_b_reference")
        with chart_panel:
            _show_stand_chart(case, stand, variable, show_reference)
            if show_reference:
                st.caption("흰 점은 같은 제품군에서 해당 스탠드의 정상 중앙값입니다.")
    _buttons(1, f"S{stand} 정상 범위와 비교하기 →")
    details, coil = st.tabs(("스탠드 전체 수치", "코일 정보"))
    with details:
        _show_stand_details(case, stand)
    with coil:
        show_coil(case)


def _compare_ranges(case, stand):
    values = case["stands"][stand - 1]
    normal = case["normal"]
    has_range = any(value["ref"] is not None for value in values.values())
    if not has_range and normal is None:
        st.warning("비교 불가 · 같은 제품군의 정상 기준과 비교 코일이 없습니다.")
        return
    if normal is None:
        st.warning("비교 불가 · 같은 제품군의 비교 정상 코일이 없습니다.")
    elif not has_range:
        st.warning("비교 불가 · 이 스탠드의 정상 범위 기준이 없습니다.")
    rows = []
    percent_rows = []
    for variable, (name, _) in VARIABLES.items():
        item = values[variable]
        matched = normal["stands"][stand - 1][variable] if normal else None
        low, high, ref = item["p05"], item["p95"], item["ref"]
        status = "비교 불가"
        if low is not None and high is not None and item["val"] is not None:
            status = "범위 안" if low <= item["val"] <= high else "범위 밖"
            if ref is not None and ref > 0:
                percent_rows.append({
                    "변수": name, "하한": (low - ref) / ref * 100, "상한": (high - ref) / ref * 100,
                    "편차": item["pct"], "범위": status,
                })
        low_value, high_value = _units(variable, low)[0], _units(variable, high)[0]
        rows.append({
            "변수": name, "단위": _units(variable, None)[1], "관측값": _cell(_units(variable, item["val"])[0]),
            "정상 범위": (f"{low_value:,.2f} ~ {high_value:,.2f}"
                       if low_value is not None and high_value is not None else ""),
            "중앙값": _cell(_units(variable, ref)[0]), "비교 정상 코일": _cell(_units(variable, matched)[0]),
            "판정": status,
        })
    st.dataframe(rows, hide_index=True, width="stretch")
    if has_range:
        st.caption("정상 범위는 같은 제품군의 5~95 분위입니다.")
    if normal:
        st.caption(f"비교 정상 코일 {normal['id']}")
    percent = pd.DataFrame(percent_rows)
    if not percent.empty:
        def build():
            view = alt.Chart(percent).encode(y=alt.Y("변수:N", title=None, sort=None,
                                                     axis=alt.Axis(labelLimit=160, labelOverlap=False)))
            band = view.mark_bar(color="#55717d", size=13).encode(x=alt.X("하한:Q", title="정상 중앙값 대비 편차 (%)"), x2="상한:Q")
            marker = view.mark_point(filled=True, size=95).encode(
                x="편차:Q", color=alt.Color("범위:N", scale=alt.Scale(domain=["범위 안", "범위 밖"], range=["#188b7d", "#ce7034"])),
                tooltip=["변수", alt.Tooltip("편차:Q", format=".2f"), "범위"],
            )
            return (band + marker).properties(height=34 * len(percent) + 40)

        show_chart(("ranges", frame_key(percent)), build, width="stretch")


def _show_comparison_details(case, stand, variable, path):
    all_values, nearby = st.tabs(("전체 수치 비교", "앞뒤 코일 추이"))
    with all_values:
        st.markdown(f"**S{stand} 전체 수치 비교**")
        _compare_ranges(case, stand)
    with nearby:
        variables = list(VARIABLES)
        variable = st.selectbox("추이 변수", variables, index=variables.index(variable),
                                format_func=lambda key: VARIABLES[key][0],
                                key=f"journey_nearby_{case['id']}_{stand}_{variable}")
        rows = nearby_observations(path, case["id"], stand, variable)
        if len(rows) < 2:
            st.caption("앞뒤 코일의 비교 관측값이 충분하지 않습니다.")
        else:
            st.line_chart(pd.DataFrame({"코일 순번": [seq for seq, _ in rows],
                                        "관측값": [_units(variable, value)[0] for _, value in rows]}),
                          x="코일 순번", y="관측값", y_label=_units(variable, None)[1])
            st.caption(f"같은 롤 구간에서 이 코일 앞뒤 30개 순번 범위의 실제 관측 {len(rows)}건을 표시합니다.")


def _show_range_plot(observed, low, high):
    left, right = min(low, observed), max(high, observed)
    padding = (right - left) * .15 or 1
    start = left - padding
    span = right - left + 2 * padding
    low_position = (low - start) / span * 100
    range_width = (high - low) / span * 100
    dot_position = (observed - start) / span * 100
    if observed < low:
        position, result = "below", "관측값이 정상 범위보다 낮아요."
    elif observed > high:
        position, result = "above", "관측값이 정상 범위보다 높아요."
    else:
        position, result = "inside", "관측값이 정상 범위 안에 있어요."

    st.html(
        f'<figure class="journey-range-plot" data-position="{position}" aria-label="정상 범위에서 관측값의 위치">'
        '<div class="journey-range-directions" aria-hidden="true"><span>낮은 값</span><span>높은 값</span></div>'
        f'<div class="journey-range-track" style="--range-start:{low_position:.3f}%;'
        f'--range-width:{range_width:.3f}%;--range-dot:{dot_position:.3f}%" aria-hidden="true">'
        '<span class="journey-range-band"></span><span class="journey-range-marker"></span></div>'
        '<figcaption class="journey-range-caption">'
        '<span class="journey-range-legend"><i></i>정상 범위</span>'
        '<span class="journey-range-legend"><i></i>관측값</span>'
        f'<strong>{result}</strong></figcaption></figure>'
    )


def _show_focused_comparison(case, stand, variable):
    item = case["stands"][stand - 1][variable]
    observed, low, high = (
        item[key] if item[key] is not None and isfinite(item[key]) else None for key in ("val", "p05", "p95")
    )
    observed_value, unit = _units(variable, observed)
    has_range = low is not None and high is not None and low <= high
    range_label = (f"{_reading(_units(variable, low)[0], unit)} ~ {_reading(_units(variable, high)[0], unit)}"
                   if has_range else "미제공")
    with st.container(border=True, key="journey_readings"):
        st.markdown(f"#### S{stand} {VARIABLES[variable][0]}")
        st.html(
            '<dl class="journey-compare-values">'
            f'<div><dt>관측값</dt><dd>{escape(_reading(observed_value, unit))}</dd></div>'
            f'<div><dt>정상 범위</dt><dd>{escape(range_label)}</dd></div></dl>'
        )
        if not has_range:
            st.info("이 스탠드의 해당 수치에는 정상 범위 기준이 없어요.")
            return
        if observed is None:
            st.info("이 코일의 관측값이 없어 정상 범위와 비교할 수 없어요.")
            return
        _show_range_plot(observed, low, high)
        st.caption("정상 범위는 같은 제품군에서 같은 스탠드를 지난 정상 코일 수치의 가운데 약 90% 구간이에요. "
                   + SITE_NOTE)


def _compare(case, local, path, focus):
    case_id = case["id"]
    record_case_visit(local, case_id, "C")
    locked = case["hide_ai_first"] and not local.has_judgment(case_id)
    _intro("관측값이 정상 범위 어디에 있나요?",
           "아래 그림에서 **띠는 정상 범위**, **점은 이 코일의 관측값**이에요.")
    first_stand, variable = focus
    variable_key = f"var_journey_{case_id}"
    variable = st.session_state.get(variable_key, variable)
    stand_at_b = st.session_state.get(f"journey_inspected_stand_{case_id}", first_stand)
    stand_key = f"journey_c_stand_{case_id}"
    stand = st.session_state.get(stand_key, stand_at_b)
    stand_select, variable_select = st.columns(2)
    stand = stand_select.selectbox("비교할 스탠드", list(range(1, len(case["stands"]) + 1)), index=stand - 1,
                                   format_func=lambda i: f"S{i}", key=f"journey_c_choice_{case_id}")
    variables = list(VARIABLES)
    variable = variable_select.selectbox("비교할 수치", variables, index=variables.index(variable),
                                         format_func=lambda key: VARIABLES[key][0], key=f"journey_c_variable_{case_id}")
    st.session_state.update({stand_key: stand, variable_key: variable})
    _show_focused_comparison(case, stand, variable)
    if locked:
        with st.container(border=True):
            st.markdown("#### 내 판단을 먼저 남겨 보세요")
            st.caption("예비 판단을 저장하면 AI 예측과 원본 정답을 함께 볼 수 있어요.")
            judgment = st.radio("예비 판단", ("정상", "이상 의심"), index=None, horizontal=True,
                                key=f"journey_judgment_choice_{case_id}")
            fault = st.selectbox("의심 유형", ["아직 모르겠음", *FAULTS]) if judgment == "이상 의심" else None
            if st.button("예비 판단 저장", type="primary", disabled=judgment is None):
                local.save_judgment(case_id, judgment == "이상 의심", FAULTS.get(fault))
                st.rerun()
        _buttons(2)
        _show_comparison_details(case, stand, variable, path)
        return
    scheme, threshold = case["eval_scheme"], case["threshold"]
    score_digits, threshold_digits = (6, 3) if scheme == "B" else (3, 4)
    prediction = "이상 예측" if case["pred"] else "정상 예측"
    truth = label_names([label.removeprefix("Anomaly_") for label in case["labels"]])
    with st.container(border=True, key="journey_ai"):
        st.markdown("#### AI 예측과 원본 정답")
        st.markdown(f"**{prediction}** · 원본 정답 **{truth}**")
        st.markdown(f"분류 결과 {CLASS_NAMES[case['kind']]} · AI 이상 점수 {case['p']:.{score_digits}f}",
                    help=AI_SCORE_HELP)
        st.caption(f"AI 예측 모델 · 판정 기준 {threshold:.{threshold_digits}f}",
                   help=f"저장된 예측의 판정 기준값은 {threshold:.6f}입니다.")
        st.caption(AI_NOTE)
    if case["kind"] in ("FP", "FN"):
        st.warning("AI 예측과 원본 정답이 달랐습니다. 관측 수치와 정상 범위를 함께 검토해 보세요.")
    _buttons(2, "교육 자료 확인하기 →")
    _show_comparison_details(case, stand, variable, path)


def _materials(case, local, path, guided):
    record_case_visit(local, case["id"], "D")
    documents = case_materials(path, case["labels"])
    published = any(item["body_md"] for item in documents)
    _intro("이 코일의 교육 자료를 확인하세요",
           "앞에서 본 수치와 자료의 징후를 연결해 보세요." if published
           else "앞에서 비교한 수치를 떠올리며 사례 문항으로 넘어가세요.")
    if not documents:
        st.info("이 사례에 연결된 교육 자료가 없습니다.")
    elif not published:
        st.info("**교육 자료 검토 대기**\n\n검토가 끝나면 이 단계에서 본문을 볼 수 있습니다.")
    if not published:
        _buttons(3, "사례 문항 풀기 →")
    locked_ids = [case_id for case_id in guided if not local.has_judgment(case_id)] if published else []
    for item in documents:
        with st.expander(f"{material_title(item)} · v{item['version']}",
                         expanded=bool(item["body_md"]) and item["content_id"] != "EDU-00"):
            st.caption(f"자료 {item['review_status']} · 연결 {item['mapping_status']} · 현장 승인 {item['site_approval']}")
            if item["reviewer"]:
                st.caption(f"검토 {item['reviewer']} · {item['reviewed_at']}")
            if item["body_md"]:
                visible = [line for line in item["body_md"].splitlines() if not any(case_id in line for case_id in locked_ids)]
                st.markdown(material_body("\n".join(visible)))
            else:
                st.info("자료와 연결의 교육 검토가 끝나면 본문이 열립니다.")
            if item["source_ref"]:
                st.caption(f"자료 출처 · {plain(item['source_ref'])}")
    if published:
        _buttons(3, "사례 문항 풀기 →")


def _quiz_form(case_id, items, pending, local):
    _intro("사례 문항을 풀어 보세요", "보기를 고르고 다음 문항으로 이동하세요. 마지막에 제출하면 정답과 해설이 열립니다.")
    drafts = st.session_state.get("journey_quiz_draft", {})
    draft = drafts.get(case_id, {})
    saved = draft.get("answers", {})
    choices = {str(item["quiz_id"]): saved[str(item["quiz_id"])] for item in pending
               if saved.get(str(item["quiz_id"])) in range(len(item["options"]))}
    ids = [str(item["quiz_id"]) for item in pending]
    current = draft.get("quiz_id")
    index = ids.index(current) if current in ids else 0
    item = pending[index]
    quiz_id = ids[index]
    last = index == len(pending) - 1
    with st.form(f"journey_quiz_{case_id}_{quiz_id}", enter_to_submit=False):
        st.caption(f"문항 {items.index(item) + 1} / {len(items)}")
        answer = st.radio(item["question"], range(len(item["options"])), index=choices.get(quiz_id),
                          format_func=item["options"].__getitem__, key=f"journey_quiz_{quiz_id}")
        with st.container(horizontal=True, horizontal_alignment="distribute"):
            back = st.form_submit_button("← 이전 문항" if index else "← 이전 단계")
            forward = st.form_submit_button("사례 답안 제출" if last else "다음 문항 →", type="primary")
    if not (back or forward):
        return
    if forward and answer is None:
        st.warning("보기를 하나 골라 주세요.")
        return
    if answer is not None:
        choices[quiz_id] = answer
    next_index = max(0, index - 1) if back else min(index + 1, len(ids) - 1)
    missing = next((position for position, key in enumerate(ids) if key not in choices), None)
    if forward and last and missing is not None:
        next_index = missing
        st.session_state.journey_quiz_notice = "아직 답하지 않은 문항이 있습니다."
    drafts[case_id] = {"quiz_id": ids[next_index], "answers": choices}
    st.session_state.journey_quiz_draft = drafts
    if forward and last and missing is None:
        local.save_quiz(pending, [choices[key] for key in ids])
        drafts.pop(case_id, None)
    _go(3 if back and not index else 4)


def _next_card(next_lesson):
    """A~E를 마친 뒤 다음 메뉴로 가는 카드 (UAT 4차: 버튼이 작아 '이상 사례 분석'으로 가는 길이 안 보였음)."""
    if not next_lesson:
        return
    with st.container(border=True, key="journey_next_card"):
        st.markdown("#### 다음 학습 · 이상 사례 분석")
        st.write("A~E 코일 학습을 마쳤어요. 다른 코일을 더 봐도 되고, 다음 단계에서 새 코일의 관측값과 "
                 "정상 참고값을 비교해 볼 수도 있어요.")
        next_lesson()


def _evaluate(case, local, all_quiz, next_lesson=None):
    items = [item for item in all_quiz if item["case_id"] == case["id"]]
    if not items:
        _intro("사례 문항을 확인하세요", "문항이 있는 다른 코일에서 학습을 이어갈 수 있습니다.")
        st.info("이 코일에 연결된 검토 문항이 없습니다.")
        _buttons(4)
        if st.button("다른 코일 선택", key="journey_no_quiz_finish"):
            _go(0)
        _next_card(next_lesson)
        return
    answer_map = local.quiz_answers()
    pending = [item for item in items if item["quiz_id"] not in answer_map]
    if pending:
        if notice := st.session_state.pop("journey_quiz_notice", None):
            st.warning(notice)
        _quiz_form(case["id"], items, pending, local)
    else:
        _intro("학습 결과를 확인하세요", "정답과 해설을 읽은 뒤 다른 코일에서 학습을 이어갈 수 있습니다.")
        score = sum(answer_map[item["quiz_id"]] for item in items)
        st.success(f"{case['id']} 학습 기록 저장 · {score}/{len(items)}개 정답")
        for item in items:
            st.markdown(f"**{item['question']}**")
            answer = item["options"][item["answer_index"]]
            st.write(f"정답 · {answer}" if answer_map[item["quiz_id"]] else f"오답 · 정답은 {answer}")
            st.caption(plain(item["explanation"]))
        with st.expander("내 학습 코드"):
            st.caption("이 학습 기록을 나중에 다시 열 때 사용합니다.")
            st.code(format_code(st.session_state.study_access_code), language=None)
        st.download_button("학습 기록 내려받기", local.export_csv(), "roll_watch_records.csv", "text/csv")
        if st.button("다른 코일 선택", key="journey_finish"):
            _go(0)
        _next_card(next_lesson)
        _buttons(4)


def show_case_journey(data, local, path, *, cases, show_coil, show_diagram, next_lesson=None):
    layout = st.container(key="coil_journey_layout")
    layout.title("A~E 코일 학습")
    step = st.session_state.get("journey_step", 0)
    case = cases.get(st.session_state.get("journey_case_id"))
    if step and case is None:
        step = 0
        st.session_state.journey_step = 0
        st.session_state.pop("journey_case_id", None)
    try:
        if step > 2 and case["hide_ai_first"] and not local.has_judgment(case["id"]):
            _go(2)
        with layout.container(border=True, key="coil_journey"):
            _step_indicator(step)
            guided = data["guided_cases"]
            if step:
                status = " · 시험용 후보" if case["candidate_status"] == "후보" else ""
                st.markdown(f"**선택 코일 {case['id']}**{status}")
                # 판단 연습 사례도 일반 사례처럼 S1 압하율에서 시작합니다.
                # guided의 핵심 변수로 시작하면 정답 변수를 미리 알려 주게 됩니다 (BUG-05).
                focus = JOURNEY_START
            if step == 0:
                _choose_case(cases, local, data["approved_quiz"])
            elif step == 1:
                _explore(case, local, show_coil, show_diagram, focus)
            elif step == 2:
                _compare(case, local, path, focus)
            elif step == 3:
                _materials(case, local, path, guided)
            else:
                _evaluate(case, local, data["approved_quiz"], next_lesson)
    except (RecordsError, sqlite3.Error):
        logger.exception("A~E 코일 학습 처리 실패 · case=%s step=%s", (case or {}).get("id"), step)
        layout.error("DB에서 학습 기록을 읽거나 저장하지 못했습니다. 연결 상태를 확인한 뒤 다시 시도해 주세요.")
