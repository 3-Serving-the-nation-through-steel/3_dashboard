"""A–E learning screens linked by the selected service-db case."""
from html import escape
import sqlite3

import altair as alt
import pandas as pd
import streamlit as st

from data_utils import CLASS_NAMES, VARIABLES, label_names
from db_bridge import case_materials, nearby_observations
from records_db import RecordsError
from study_session import format_code


STEPS = ("사례 선택", "공정 탐색", "정상 비교·AI 분석", "교육 콘텐츠", "문항·학습 기록")
GROUPS = ("미지정", "우리 팀", "타 팀")
FAULTS = {"전동기": "Electric", "베어링": "Bearing", "작업 롤": "WorkRoll", "압하율": "Reduction"}


_GUIDE_STYLE = """
<style>
.journey-steps { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:8px;
    padding:0; margin:0; list-style:none; }
.journey-steps li { min-width:0; display:flex; align-items:center; gap:8px; padding:8px 9px;
    border:1px solid var(--rw-line); border-radius:8px; background:var(--rw-surface); color:var(--rw-muted); }
.journey-steps li[aria-current="step"] { border-color:#4b998c; background:var(--rw-active); color:var(--rw-ink); }
.journey-step-letter { display:grid; place-items:center; min-width:25px; height:25px; border-radius:6px;
    background:var(--rw-surface-raised); color:var(--rw-muted); font-size:.82rem; font-weight:750; }
[aria-current="step"] .journey-step-letter { background:var(--rw-accent); color:var(--rw-accent-ink); }
.journey-step-name { font-size:.8rem; line-height:1.25; overflow-wrap:anywhere; }
.journey-guide { position:relative; padding:12px 15px 13px; margin:8px 0 2px;
    border:1px solid #4b998c; border-radius:11px; background:var(--rw-active); color:var(--rw-ink); }
.journey-guide::before { content:''; position:absolute; width:10px; height:10px; left:20px; top:-6px;
    background:inherit; border-top:1px solid #4b998c; border-left:1px solid #4b998c; transform:rotate(45deg); }
.journey-guide-label { font-size:.72rem; font-weight:750; letter-spacing:.02em; color:var(--rw-accent); }
.journey-guide > strong { display:block; margin:2px 0 3px; font-size:1rem; }
.journey-guide p { color:var(--rw-muted); line-height:1.5; font-size:.86rem; margin:0; }
.journey-guide p strong { color:var(--rw-ink); }
@media (max-width:680px) {
    .journey-steps { display:flex; gap:5px; }
    .journey-steps li { padding:5px; justify-content:center; }
    .journey-steps li[aria-current="step"] { flex:1; justify-content:flex-start; }
    .journey-steps li:not([aria-current="step"]) .journey-step-name {
        position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; }
    .journey-step-letter { min-width:22px; height:22px; }
}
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


def show_preview_guide():
    _show_guide(
        "공장 전경에서 냉간압연 구역을 찾아보세요.",
        "**‘냉간압연으로 이동’**을 눌러 강판이 얇아지는 과정을 살펴보세요. 확인 문제를 풀면 ‘다음 · 정상 공정 이해’가 열립니다.",
    )


def _go(step):
    st.session_state.journey_step = step
    st.session_state.scroll_to_page_top = True
    st.rerun()


def _buttons(step, next_label=None):
    left, right = st.columns(2)
    if left.button(f"← {chr(64 + step)} {STEPS[step - 1]}", key=f"journey_back_{step}"):
        _go(step - 1)
    if next_label and right.button(next_label, type="primary", key=f"journey_forward_{step}"):
        _go(step + 1)


def _choose_case(cases, local, global_quiz):
    _show_guide(
        "먼저 학습할 코일을 골라 주세요.",
        "일반 학습이나 판단 연습을 고르고, 아래의 학습할 코일 목록에서 한 건을 선택하세요. **‘이 코일로 공정 탐색 시작’**을 누르면 같은 코일로 다음 단계가 열립니다.",
    )
    profile = local.profile()
    if profile:
        st.caption(f"학습자 {profile[0]} · {profile[1]}")
    if profile:
        with st.expander("이 코드로 저장한 코일 학습 기록"):
            history = local.journey_history()
            if history:
                rows = {}
                for case_id, stage in history:
                    rows.setdefault(case_id, []).append(stage)
                st.dataframe([{"코일": case_id, "기록된 단계": " · ".join(stages)}
                              for case_id, stages in rows.items()], hide_index=True)
            counts = local.quiz_answers()
            st.caption(f"저장된 DB 응답 {len(counts)}개")
    global_quiz("사전")
    mode = st.radio("학습 방식", ("일반 학습", "판단 연습"), horizontal=True, key="journey_mode")
    candidates = {case_id: case for case_id, case in cases.items()
                  if case["hide_ai_first"] == (mode == "판단 연습")}
    if not candidates:
        st.info("이 방식에서 선택할 사례가 없습니다.")
        return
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
    if not choices:
        st.info("선택한 조건의 사례가 없습니다.")
        return
    with st.form("journey_case_selection"):
        case_id = st.selectbox("학습할 코일", [case["id"] for case in choices], index=None,
                               key="journey_candidate")
        col1, col2 = st.columns(2)
        alias = col1.text_input("별칭", value=profile[0] if profile else "", max_chars=30)
        group = col2.selectbox("참여 구분", GROUPS, index=GROUPS.index(profile[1]) if profile else 0)
        start = st.form_submit_button("이 코일로 공정 탐색 시작", type="primary")
    if start:
        if case_id is None:
            st.warning("학습할 코일을 하나 골라 주세요.")
            return
        local.start_case(alias.strip() or "ROLL WATCH 학습자", group, case_id)
        st.session_state.journey_case_id = case_id
        _go(1)


def _units(variable, value):
    scale, unit = {
        "reduction": (100, "%"), "force": (.000001, "MN"), "torque": (.001, "kN·m"),
        "tension_in": (.001, "kN"), "tension_out": (.001, "kN"),
        "work_roll_diam": (1, "mm"), "work_roll_mileage": (1, "원본 단위"),
    }.get(variable, (1, VARIABLES[variable][1] if variable in VARIABLES else ""))
    return (round(value * scale, 3) if value is not None else None), unit


def _explore(case, local, show_coil, walk):
    local.visit(case["id"], "B")
    _show_guide(
        "그림에서 스탠드를 하나 눌러 보세요.",
        "강판이 입측에서 출측으로 이동하는 순서대로 S1~S5를 눌러 각 위치의 수치를 확인하세요. 다음 화면에서 **같은 코일의 관측값**을 정상 범위와 비교합니다.",
    )
    show_coil(case)
    point = walk(case)
    stand = point if 1 <= point <= 5 else 1
    st.session_state[f"journey_inspected_stand_{case['id']}"] = stand
    st.subheader(f"S{stand} 관측 수치")
    rows = [(variable, name, case["stands"][stand - 1][variable]["val"], case["stands"][stand - 1][variable]["ref"])
            for variable, (name, _) in VARIABLES.items()]
    equipment_names = {"tension_in": "앞 장력", "tension_out": "뒤 장력",
                       "work_roll_diam": "작업 롤 지름", "work_roll_mileage": "롤 주행거리"}
    rows += [(key, equipment_names[key], val, None) for key, val in case["physical"][stand - 1].items()]
    st.dataframe([{"변수": name, "관측값": _units(key, value)[0], "정상 중앙값": _units(key, ref)[0],
                   "단위": _units(key, value)[1]} for key, name, value, ref in rows], hide_index=True)
    st.caption("공란은 참고값 미제공입니다. 그래프의 가로축은 스탠드 위치입니다.")
    variable = st.selectbox("다섯 스탠드에서 비교할 변수", list(VARIABLES), index=list(VARIABLES).index("motor_power"),
                            format_func=lambda key: VARIABLES[key][0], key="journey_b_variable")
    values = pd.DataFrame({
        "스탠드": [f"S{i}" for i in range(1, 6)],
        "관측값": [_units(variable, data[variable]["val"])[0] for data in case["stands"]],
        "정상 중앙값": [_units(variable, data[variable]["ref"])[0] for data in case["stands"]],
    })
    series = ["관측값"]
    if values["정상 중앙값"].notna().any():
        series.append("정상 중앙값")
    st.line_chart(values, x="스탠드", y=series, y_label=_units(variable, None)[1])
    _buttons(1, "C 정상 비교·AI 분석 →")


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
        if low is not None and high is not None:
            status = "범위 안" if low <= item["val"] <= high else "범위 밖"
            if ref is not None and ref > 0:
                percent_rows.append({
                    "변수": name, "하한": (low - ref) / ref * 100, "상한": (high - ref) / ref * 100,
                    "편차": item["pct"], "범위": status,
                })
        rows.append({
            "변수": name, "관측값": _units(variable, item["val"])[0], "중앙값": _units(variable, ref)[0],
            "정상 하한": _units(variable, low)[0], "정상 상한": _units(variable, high)[0],
            "단위": _units(variable, None)[1], "비교 정상 코일값": _units(variable, matched)[0],
            "범위": status,
        })
    st.dataframe(rows, hide_index=True)
    if has_range:
        st.caption("정상 범위는 같은 제품군의 5~95 분위입니다.")
    if normal:
        st.caption(f"비교 정상 코일 {normal['id']}")
    percent = pd.DataFrame(percent_rows)
    if not percent.empty:
        view = alt.Chart(percent).encode(y=alt.Y("변수:N", title=None))
        band = view.mark_bar(color="#55717d", size=13).encode(x=alt.X("하한:Q", title="정상 중앙값 대비 편차 (%)"), x2="상한:Q")
        marker = view.mark_point(filled=True, size=95).encode(
            x="편차:Q", color=alt.Color("범위:N", scale=alt.Scale(domain=["범위 안", "범위 밖"], range=["#188b7d", "#ce7034"])),
            tooltip=["변수", alt.Tooltip("편차:Q", format=".2f"), "범위"],
        )
        st.altair_chart((band + marker).properties(height=172), width="stretch")


def _compare(case, local, path):
    local.visit(case["id"], "C")
    locked = case["hide_ai_first"] and not local.has_judgment(case["id"])
    if locked:
        _show_guide(
            "내 판단을 먼저 저장하세요.",
            "앞에서 살펴본 관측값과 제공된 비교 자료를 바탕으로 **판단을 저장하면 AI 예측과 원본 라벨이 열립니다.**",
        )
    else:
        _show_guide(
            "AI 예측과 원본 라벨을 확인하세요.",
            "아래에서 예측과 원본 라벨의 일치 여부를 확인한 뒤 교육 콘텐츠로 이동하세요.",
        )
    stand_at_b = st.session_state.get(f"journey_inspected_stand_{case['id']}", 1)
    stand = st.radio("정상값과 비교할 스탠드", list(range(1, 6)), index=stand_at_b - 1,
                     horizontal=True, format_func=lambda i: f"S{i}",
                     key=f"journey_c_stand_{case['id']}")
    _compare_ranges(case, stand)
    with st.expander("같은 롤 구간의 앞뒤 코일 보기"):
        variable = st.selectbox("추이 변수", list(VARIABLES), format_func=lambda key: VARIABLES[key][0], key="journey_nearby")
        rows = nearby_observations(path, case["id"], stand, variable)
        if len(rows) < 2:
            st.caption("앞뒤 코일의 비교 관측값이 충분하지 않습니다.")
        else:
            st.line_chart(pd.DataFrame({"코일 순번": [seq for seq, _ in rows],
                                        "관측값": [_units(variable, value)[0] for _, value in rows]}),
                          x="코일 순번", y="관측값", y_label=_units(variable, None)[1])
            st.caption(f"같은 롤 구간에서 이 코일 앞뒤 30개 순번 범위의 실제 관측 {len(rows)}건을 표시합니다.")
    if locked:
        with st.form("journey_judgment"):
            judgment = st.radio("예비 판단", ("정상", "이상 의심"), index=None, horizontal=True)
            fault = st.selectbox("의심 유형", ["아직 모르겠음", *FAULTS])
            submit = st.form_submit_button("예비 판단 저장")
        if submit:
            if judgment is None:
                st.warning("예비 판단을 선택해 주세요.")
            else:
                local.save_judgment(case["id"], judgment == "이상 의심", FAULTS.get(fault) if judgment == "이상 의심" else None)
                st.rerun()
        _buttons(2)
        return
    st.subheader("AI 예측과 원본 라벨")
    pred, truth = st.columns(2)
    scheme, threshold = case["eval_scheme"], case["threshold"]
    score_digits, threshold_digits = (6, 3) if scheme == "B" else (3, 4)
    pred.metric("AI 이상 점수", f"{case['p']:.{score_digits}f}",
                help=f"저장된 예측의 판정 임계값은 {threshold:.6f}입니다.")
    pred.write("이상 예측" if case["pred"] else "정상 예측")
    pred.caption(f"{case['model']} · 평가 {scheme} · 임계값 {threshold:.{threshold_digits}f}")
    truth.write(label_names([label.removeprefix("Anomaly_") for label in case["labels"]]))
    truth.metric("분류 결과", CLASS_NAMES[case["kind"]])
    if case["kind"] in ("FP", "FN"):
        st.warning("AI 예측과 원본 라벨이 달랐습니다. 관측 수치와 정상 범위를 함께 검토해 보세요.")
    _buttons(2, "D 교육 콘텐츠 →")


def _materials(case, local, path, guided):
    local.visit(case["id"], "D")
    _show_guide(
        "이 코일에 연결된 교육 자료를 읽어 보세요.",
        "C에서 봤던 수치와 자료에 설명된 징후를 연결해 보세요. **무엇을 확인하고 기록한 뒤 선임에게 전달할지** 살펴보고 E로 이동하세요.",
    )
    locked_ids = [case_id for case_id in guided if not local.has_judgment(case_id)]
    documents = case_materials(path, case["labels"])
    if not documents:
        st.info("이 사례에 연결된 교육 자료가 없습니다.")
    for item in documents:
        with st.expander(f"{item['content_id']} v{item['version']} · {item['title']}", expanded=item["content_id"] != "EDU-00"):
            st.caption(f"자료 {item['review_status']} · 연결 {item['mapping_status']} · 현장 승인 {item['site_approval']}")
            if item["reviewer"]:
                st.caption(f"검토 {item['reviewer']} · {item['reviewed_at']}")
            if item["body_md"]:
                visible = [line for line in item["body_md"].splitlines() if not any(case_id in line for case_id in locked_ids)]
                st.markdown("\n".join(visible))
            else:
                st.info("자료와 연결의 교육 검토가 끝나면 본문이 열립니다.")
            if item["source_ref"]:
                st.caption(f"자료 출처 · {item['source_ref']}")
    _buttons(3, "E 연결 문항 풀기 →")


def _evaluate(case, local, all_quiz, global_quiz):
    items = [item for item in all_quiz if item["case_id"] == case["id"]]
    if not items:
        _show_guide("뒤로 돌아가 다른 사례를 선택할 수 있습니다.", "이 코일에는 검토를 통과한 연결 문항이 아직 없습니다.")
        st.info("이 코일에 연결된 검토 문항이 없습니다.")
        _buttons(4)
        if st.button("다른 코일 선택", key="journey_no_quiz_finish"):
            _go(0)
        return
    answer_map = local.quiz_answers()
    if all(item["quiz_id"] in answer_map for item in items):
        _show_guide(
            "해설을 확인하고 다음 코일로 가세요.",
            "이 코일의 답안이 저장됐습니다. 아래의 내 학습 코드를 보관하면 나중에 같은 기록을 다시 열 수 있습니다.",
        )
        score = sum(answer_map[item["quiz_id"]] for item in items)
        st.success(f"{case['id']} 학습 기록 저장 · {score}/{len(items)}개 정답")
        for item in items:
            st.markdown(f"**{item['question']}**")
            st.write(f"{'정답' if answer_map[item['quiz_id']] else '오답'} · 정답은 {item['options'][item['answer_index']]}")
            st.caption(item["explanation"])
        with st.expander("내 학습 코드"):
            st.caption("이 학습 기록을 나중에 다시 열 때 사용합니다.")
            st.code(format_code(st.session_state.study_access_code), language=None)
        if all(item["quiz_id"] in answer_map for item in all_quiz if item["quiz_kind"] == "사례"):
            global_quiz("사후")
        st.download_button("학습 기록 내려받기", local.export_csv(), "roll_watch_records.csv", "text/csv")
        if st.button("다른 코일 선택", key="journey_finish", type="primary"):
            _go(0)
    else:
        _show_guide(
            "이 코일에서 배운 내용을 문제로 확인하세요.",
            "C에서 비교한 값과 D에서 읽은 자료를 떠올리며 보기를 하나씩 고르세요. **‘사례 답안 제출’**을 누르면 답안이 저장되고 정답과 해설이 열립니다.",
        )
        st.caption(f"선택한 {case['id']}에 연결된 문항입니다. 학습 기록 저장 위치는 {local.backend_label}입니다.")
        with st.form(f"journey_quiz_{case['id']}"):
            answers = [st.radio(item["question"], range(len(item["options"])), index=None,
                                format_func=item["options"].__getitem__, key=f"journey_quiz_{item['quiz_id']}")
                       for item in items]
            submit = st.form_submit_button("사례 답안 제출", type="primary")
        if submit:
            if None in answers:
                st.warning("모든 문항에 답한 뒤 제출해 주세요.")
            else:
                local.save_quiz(items, answers)
                st.rerun()
    _buttons(4)


def show_case_journey(data, local, path, *, cases, show_coil, walk, global_quiz):
    st.title("A~E 코일 학습")
    step = st.session_state.get("journey_step", 0)
    case = cases.get(st.session_state.get("journey_case_id"))
    if step and case is None:
        step = 0
        st.session_state.journey_step = 0
        st.session_state.pop("journey_case_id", None)
    try:
        if step > 2 and case["hide_ai_first"] and not local.has_judgment(case["id"]):
            _go(2)
        _step_indicator(step)
        if step:
            status = " · 시험용 후보" if case["candidate_status"] == "후보" else ""
            st.markdown(
                f"**선택 코일 {case['id']}** · Dataset {case['dataset_id']} · 제품군 {case['product_id']}{status}"
            )
        if step == 0:
            _choose_case(cases, local, global_quiz)
        elif step == 1:
            _explore(case, local, show_coil, walk)
        elif step == 2:
            _compare(case, local, path)
        elif step == 3:
            _materials(case, local, path, data["guided_cases"])
        else:
            _evaluate(case, local, data["approved_quiz"], global_quiz)
    except (RecordsError, sqlite3.Error):
        st.error("DB에서 학습 기록을 읽거나 저장하지 못했습니다. 연결 상태를 확인한 뒤 다시 시도해 주세요.")
