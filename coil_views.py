"""코일 수치, 스탠드 비교 표와 편차 그래프."""
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from chart_cache import show_chart
from data_utils import SITE_NOTE, VARIABLES, display_value, tension_text
from glossary import PROCESS_TERMS, VARIABLE_GUIDE, VARIABLE_GUIDE_EMPHASIS
from mill_diagram import mill_diagram


def fmt(variable, value):
    return f"{display_value(variable, value):,.2f}"


def show_coil(case):
    entry, exit_ = case["entry"], case["exit"]
    st.caption(f"사례 {case['id']} · 제품군 {case['prod']}")
    # UAT(광우님): 좁은 칸에서 metric 숫자가 "1,137…"처럼 잘려서, 줄바꿈되는 카드 격자로 보여 줍니다.
    facts = (
        ("입측 두께", f"{entry['thickness']} mm", None),
        ("출측 두께", f"{exit_['thickness']} mm", None),
        ("폭", f"{entry['width']:,} mm", None),
        ("입측 항복강도", f"{entry['ys']:g} MPa", PROCESS_TERMS["항복강도"]),
        ("출측 항복강도", f"{exit_['ys']:g} MPa", PROCESS_TERMS["항복강도"]),
    )
    cells = []
    for name, value, note in facts:
        title = f' title="{escape(note)}"' if note else ""
        cells.append(f"<div><dt>{escape(name)}</dt><dd{title}>{escape(value)}</dd></div>")
    st.html(f'<dl class="rw-coil-facts" aria-label="소재 조건">{"".join(cells)}</dl>')
    if entry["thickness"] > 0:
        reduction = 100 * (entry["thickness"] - exit_["thickness"]) / entry["thickness"]
        st.caption(f"입측에서 출측까지 두께 감소율 {reduction:.1f}% · 입측·출측 두께로 계산")


def graph(case, variable, stand, normal_p95):
    name, unit = VARIABLES[variable]
    definition, reading, example = (
        text.replace(phrase, f"**{phrase}**", 1)
        for text, phrase in zip(VARIABLE_GUIDE[variable], VARIABLE_GUIDE_EMPHASIS[variable], strict=True)
    )
    with st.container(border=True):
        st.markdown(f"**{name} 읽는 법**")
        st.write(definition)
        st.caption(reading)
        if stand is not None:
            sample = case["stands"][stand - 1][variable]
            suffix = f" {unit}" if unit else ""
            pct = sample["pct"]
            deviation = f"정상 참고값 대비 {pct:+.1f}%" if pct else "표시 정밀도에서 편차 0.0%"
            st.write(
                f"Stand {stand}에서 **관측값 {fmt(variable, sample['val'])}{suffix}**, "
                f"**정상 참고값 {fmt(variable, sample['ref'])}{suffix}** · {deviation}"
            )
        with st.expander("쉬운 예시로 읽기"):
            st.write(example)

    band = normal_p95.get(variable)
    chart_key = ("deviation", variable, stand, band, st.context.theme.type,
                 tuple((s[variable]["val"], s[variable]["ref"], s[variable]["pct"]) for s in case["stands"]))
    show_chart(chart_key, lambda: deviation_chart(case, variable, stand, band), width="stretch")
    band_text = f" 회색 띠는 정상 코일 95%가 들어오는 편차 범위(±{band:.1f}%)입니다." if band else ""
    st.caption("막대는 각 스탠드에서 관측값이 제품군 정상 참고값보다 몇 % 크거나(위) 작은지(아래) 보여 줍니다."
               + band_text + " " + SITE_NOTE)
    suffix = f" ({unit})" if unit else ""
    values = pd.DataFrame({
        "스탠드": [f"S{i}" for i in range(1, 6)],
        f"관측값{suffix}": [display_value(variable, s[variable]["val"]) for s in case["stands"]],
        f"제품군 정상 참고값{suffix}": [display_value(variable, s[variable]["ref"]) for s in case["stands"]],
        "참고값 대비": [deviation_pct(s[variable]["pct"]) for s in case["stands"]],
    })
    st.dataframe(values, hide_index=True, width="stretch", column_config={
        f"관측값{suffix}": st.column_config.NumberColumn(format="localized"),
        f"제품군 정상 참고값{suffix}": st.column_config.NumberColumn(format="localized"),
        "참고값 대비": st.column_config.NumberColumn(format="%+.1f%%"),
    })


def deviation_pct(value):
    """표시 정밀도(소수 첫째 자리)로 맞추고 -0.0을 0.0으로 바꿉니다."""
    return round(value, 1) + 0.0


def deviation_chart(case, variable, stand=None, band=None):
    """스탠드별 '정상 참고값 대비 편차(%)' 막대. 값의 크기가 커도 차이가 보이도록 편차를 그립니다."""
    title = "참고값 대비 편차 (%)"
    values = pd.DataFrame({
        "스탠드": [f"S{i}" for i in range(1, 6)],
        "편차": [deviation_pct(s[variable]["pct"]) for s in case["stands"]],
        "관측값": [display_value(variable, s[variable]["val"]) for s in case["stands"]],
        "참고값": [display_value(variable, s[variable]["ref"]) for s in case["stands"]],
    })
    # 글자는 막대 색이 아닌 본문 색으로 씁니다(.streamlit/config.toml의 textColor).
    text_color = "#17283b" if st.context.theme.type == "light" else "#eff4f7"
    # 0을 가운데 두고 위아래를 같은 폭으로 맞춰 증감 방향을 바로 비교하게 합니다.
    limit = max([*values["편차"].abs(), band or 0, 1]) * 1.25
    y_scale = alt.Scale(domain=[-limit, limit], nice=False)
    x = alt.X("스탠드:N", title="스탠드 위치", axis=alt.Axis(labelAngle=0))
    selected = f"S{stand}" if stand else None

    layers = []
    if band:
        layers.append(alt.Chart(pd.DataFrame({"하한": [-band], "상한": [band]})).mark_rect(
            color="gray", opacity=0.15,
        ).encode(y=alt.Y("하한:Q", scale=y_scale, title=title), y2="상한:Q"))
    layers.append(alt.Chart(pd.DataFrame({"기준": [0]})).mark_rule(color="gray", strokeWidth=1).encode(
        y=alt.Y("기준:Q", scale=y_scale, title=title),
    ))
    base = alt.Chart(values).encode(x=x)
    layers.append(base.mark_bar(size=28, cornerRadiusEnd=4).encode(
        y=alt.Y("편차:Q", scale=y_scale, title=title),
        opacity=(alt.condition(alt.datum["스탠드"] == selected, alt.value(1.0), alt.value(0.45))
                 if selected else alt.value(1.0)),
        tooltip=[
            alt.Tooltip("스탠드:N"),
            alt.Tooltip("편차:Q", title="참고값 대비 (%)", format="+.1f"),
            alt.Tooltip("관측값:Q", format=",.2f"),
            alt.Tooltip("참고값:Q", title="정상 참고값", format=",.2f"),
        ],
    ))
    # 막대가 거의 0이어도 값을 읽을 수 있게 막대 끝에 편차를 적습니다.
    for keep, offset in (("datum['편차'] >= 0", -8), ("datum['편차'] < 0", 12)):
        layers.append(base.transform_filter(keep).mark_text(dy=offset, fontSize=12, color=text_color).encode(
            y=alt.Y("편차:Q", scale=y_scale, title=title),
            text=alt.Text("편차:Q", format="+.1f"),
        ))
    return alt.layer(*layers).properties(height=260)


def stand_table(case, stand):
    sample = case["stands"][stand - 1]
    similar = case.get("normal")
    rows = []
    for key, (name, unit) in VARIABLES.items():
        row = {"변수": name, "단위": unit or "원본에 없음", "관측값": fmt(key, sample[key]["val"]),
               "제품군 참고값": fmt(key, sample[key]["ref"]),
               "참고값 대비": f"{sample[key]['pct']:+.1f}%"}
        if similar:
            row["유사 정상 관측값"] = fmt(key, similar["stands"][stand - 1][key])
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("제품군 참고값은 정상 대표값이고, 유사 정상 관측값은 예제에 연결된 정상 코일 한 건의 값입니다.")
    tension = case.get("tension")
    if tension and len(tension) == 6:
        st.markdown(f"**장력** · 입측 {tension_text(tension[stand - 1])} · 출측 {tension_text(tension[stand])}")
        st.caption(PROCESS_TERMS["장력"])


def show_journey_diagram(case):
    stage_key = f"stage_{case['id']}"
    diagram_key = f"mill_{case['id']}"

    def on_diagram_stage_change():
        clicked = st.session_state[diagram_key].stage
        if type(clicked) is int and 0 <= clicked <= len(case["stands"]) + 1:
            st.session_state[stage_key] = clicked

    mill_diagram(
        data={
            "stage": st.session_state[stage_key],
            "entry": f"{case['entry']['thickness']:g} mm",
            "exit": f"{case['exit']['thickness']:g} mm",
            "short_labels": True,
        },
        key=diagram_key,
        on_stage_change=on_diagram_stage_change,
    )
