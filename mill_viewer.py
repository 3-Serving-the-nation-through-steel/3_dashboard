"""Interactive teaching model for the coil selected in case analysis."""
from math import isfinite
from numbers import Real
from pathlib import Path

import streamlit as st

from data_utils import VARIABLES, display_value, tension_text
from glossary import PROCESS_STAGES


STOP_NAMES = ("입측", "S1", "S2", "S3", "S4", "S5", "출측")
STAND_NOTES = (
    "입측에서 넘어온 강판이 위아래 작업 롤 사이를 처음 통과합니다.",
    "S1을 지난 강판을 다시 눌러 두께를 줄입니다.",
    "롤이 강판을 **누르는 힘은 압연력**, 스탠드 사이에서 **당기는 힘은 장력**입니다.",
    "앞 스탠드를 통과한 강판을 목표 두께에 더 가깝게 맞춥니다.",
    "마지막으로 압연한 강판을 출측 두께계와 권취기로 보냅니다.",
)

_HTML = """
<section class="mill3d" aria-label="냉간압연 공정 3D 보기">
    <div class="mill3d-view">
        <canvas tabindex="0" aria-label="3D 공정 설비. 방향키로 회전하고 더하기와 빼기로 확대 또는 축소합니다."></canvas>
        <p class="mill3d-fallback" hidden>이 브라우저에서는 3D 장면을 열 수 없습니다. 아래 위치 버튼으로 수치를 확인할 수 있어요.</p>
        <div class="mill3d-markers" hidden aria-label="제철소 공정 위치"></div>
        <div class="mill3d-view-controls" aria-label="보기 조작">
            <button type="button" data-action="zoom-out" aria-label="축소">−</button>
            <button type="button" data-action="zoom-in" aria-label="확대">+</button>
            <button type="button" data-action="reset">전체 보기</button>
            <button type="button" data-action="fullscreen" aria-pressed="false">⛶ 전체 화면</button>
        </div>
        <!-- UAT 4차: 재생 버튼이 아래 버튼 줄에 있어 찾기 어려워, 그림 가운데 아래에 겹쳐 둡니다. -->
        <div class="mill3d-play-overlay">
            <button type="button" class="mill3d-play" data-action="play" aria-pressed="false">▶ 공정 재생</button>
            <button type="button" class="mill3d-speed" data-action="next-stage" hidden>다음 공정 ▶</button>
            <button type="button" class="mill3d-speed" data-action="speed" aria-label="재생 속도 1배, 누르면 2배">1×</button>
        </div>
    </div>
    <div class="mill3d-panel">
        <div class="mill3d-controls">
            <button type="button" data-action="focus">선택 위치로 줌</button>
            <button type="button" data-action="enter" hidden>냉간압연으로 이동 →</button>
            <button type="button" data-action="overview" hidden>← 제철소 전경</button>
        </div>
        <div class="mill3d-stops mill3d-factory-stops" role="group" aria-label="제철소 공정 순서" hidden></div>
        <div class="mill3d-stops mill3d-mill-stops" role="group" aria-label="냉간압연 위치 선택">
            __STOPS__
        </div>
        <div class="mill3d-controls mill3d-lesson-controls" hidden>
            <button type="button" data-action="previous">← 이전 위치</button>
            <button type="button" data-action="next">다음 위치 →</button>
        </div>
        <div class="mill3d-route-status" data-route-status role="status" hidden></div>
        <div class="mill3d-detail" aria-live="polite">
            <strong data-detail="title"></strong>
            <p data-detail="note"></p>
            <dl data-detail="metrics"></dl>
            <p data-detail="prompt" hidden></p>
        </div>
    </div>
</section>
""".replace("__STOPS__", "".join(
    f'<button type="button" data-stop="{i}" aria-pressed="false">{name}</button>'
    for i, name in enumerate(STOP_NAMES)
))

_CSS = """
.mill3d { color: var(--rw-ink, #eff4f7); background: var(--rw-surface, #192833);
    border: 1px solid var(--rw-line, #3a5361); border-radius: 1rem; overflow: hidden; }
.mill3d [hidden] { display: none !important; }
.mill3d-view { position: relative; height: clamp(20rem, 44vw, 33rem); isolation: isolate;
    background: radial-gradient(ellipse at 52% 25%, #304856, #111d27 70%, #0c1620); }
.mill3d-view[data-scene="factory"] { background: linear-gradient(180deg,#a5c8cf,#7aa7b4 60%,#386577); }
.mill3d-view canvas { display: block; width: 100%; height: 100%; cursor: grab; touch-action: none; }
.mill3d-view canvas:active { cursor: grabbing; }
.mill3d-view canvas:focus-visible { outline-offset: -3px; }
.mill3d :is(canvas, button):focus-visible { outline: 2px solid var(--rw-accent, #75decb); }
.mill3d button { font: inherit; font-size: .86rem; font-weight: 620; padding: .46rem .72rem;
    min-height: 2.4rem; cursor: pointer; border: 1px solid var(--rw-line, #3a5361); border-radius: .48rem;
    color: inherit; background: var(--rw-surface-raised, #1e303c); }
.mill3d button:hover { border-color: var(--rw-accent, #75decb); }
.mill3d button:disabled { opacity: .48; cursor: default; }
.mill3d-view-controls { position: absolute; top: .75rem; right: .75rem; display: flex; gap: .4rem; }
.mill3d-view-controls button { min-width: 2.4rem; color: #eff4f7; background: #13212ce8; border-color: #527080; }
.mill3d-play-overlay { position: absolute; left: 50%; bottom: .9rem; transform: translateX(-50%); z-index: 2;
    display: flex; gap: .45rem; align-items: center; }
.mill3d .mill3d-play-overlay button.mill3d-speed { min-height: 2.8rem; min-width: 3.4rem; white-space: nowrap; border-radius: 999px;
    color: #eff4f7; background: #13212ce8; border-color: #527080; font-weight: 700; box-shadow: 0 6px 18px #0b161f73; }
.mill3d .mill3d-play-overlay button.mill3d-play { font-size: .98rem; padding: .6rem 1.3rem; min-height: 2.8rem;
    border-radius: 999px; box-shadow: 0 6px 18px #0b161f73; }
.mill3d:fullscreen { overflow: auto; border-radius: 0; }
.mill3d:fullscreen .mill3d-view { height: 78vh; }
.mill3d-markers { position: absolute; inset: 0; overflow: hidden; pointer-events: none; }
.mill3d .mill3d-markers button { position: absolute; transform: translate(-50%, -100%);
    pointer-events: auto; min-height: 1.9rem; padding: .28rem .5rem; font-size: .75rem;
    white-space: nowrap; color: #eff4f7; background: #172630ed; border-color: #648997; }
.mill3d .mill3d-markers button[aria-pressed="true"] { background: #21494b; color: #a2ebd9; }
.mill3d .mill3d-place { position: absolute; transform: translate(-50%, -50%); border-radius: .25rem;
    padding: .18rem .42rem; white-space: nowrap; color: #edf9ff; background: #173746d9;
    font-size: .75rem; font-weight: 650; pointer-events: none; }
.mill3d-panel { padding: .9rem 1rem 1rem; display: grid; gap: .8rem; }
.mill3d-controls, .mill3d-stops { display: flex; flex-wrap: wrap; gap: .4rem; }
.mill3d button.mill3d-play { color: #123139; background: #92decc; border-color: #92decc; }
.mill3d button[aria-pressed="true"]:not(.mill3d-play) { color: var(--rw-accent, #75decb);
    background: var(--rw-active, #193b43); border-color: currentColor; }
.mill3d-stops button { min-width: 3rem; }
.mill3d-route-status { justify-self: start; color: var(--rw-accent, #75decb); font-size: .82rem; font-weight: 650; }
.mill3d-detail { display: grid; gap: .35rem; min-width: 0;
    padding-top: .8rem; border-top: 1px solid var(--rw-line, #3a5361); }
.mill3d-detail > strong { font-size: 1.05rem; }
.mill3d-detail p strong { color: var(--rw-ink, #eff4f7); }
.mill3d-detail p { margin: 0; color: var(--rw-muted, #b3c2cc); font-size: .88rem; }
.mill3d-detail dl { display: flex; flex-wrap: wrap; gap: .65rem 1.2rem; margin: .28rem 0 0; }
.mill3d-detail dt { color: var(--rw-muted, #b3c2cc); font-size: .78rem; }
.mill3d-detail dd { margin: .12rem 0 0; font-size: .94rem; font-variant-numeric: tabular-nums; }
.mill3d-fallback { position: absolute; inset: 35% 1.1rem auto; color: #eff4f7; text-align: center; margin: 0; }
@media (max-width: 560px) {
    .mill3d-view { height: 21rem; }
    .mill3d .mill3d-markers button, .mill3d .mill3d-place { font-size: .64rem; padding: .15rem .30rem; }
    .mill3d .mill3d-markers button { min-height: 1.45rem; }
    .mill3d-panel { padding: .8rem; }
}
"""

EMPHASIS_JS = """
function setEmphasizedText(element, text) {
    const nodes = text.split("**").map((part, index) => {
        if (index % 2 === 0) return document.createTextNode(part);
        const strong = document.createElement("strong");
        strong.textContent = part;
        return strong;
    });
    element.replaceChildren(...nodes);
}
"""
_JS = EMPHASIS_JS + "\n".join(Path(__file__).with_name(name).read_text(encoding="utf-8")
                             for name in ("factory_model.js", "mill_viewer.js"))
_viewer = st.components.v2.component("roll_watch_mill_3d", html=_HTML, css=_CSS, js=_JS)
PREVIEW_KEY = "factory_mill_view"


def _number(value, unit):
    return f"{value:,.2f} {unit}".strip() if isinstance(value, Real) and isfinite(value) else "자료 없음"


def _measurement(variable, value, unit):
    return _number(display_value(variable, value), unit) if isinstance(value, Real) else "자료 없음"


def _mill_stops(case, focus_variable):
    name, unit = VARIABLES[focus_variable]
    unit = unit or ""
    entry = case["entry"]
    exit_ = case["exit"]
    stops = [{
        "title": "입측 · 코일 풀림기",
        "note": "코일을 풀면 띠 모양의 강판이 S1으로 들어갑니다.",
        "metrics": [("입측 두께", _number(entry["thickness"], "mm")), ("강판 폭", _number(entry["width"], "mm"))],
    }]
    for stand, (sample, note) in enumerate(zip(case["stands"], STAND_NOTES, strict=True), start=1):
        values = sample[focus_variable]
        metrics = [
            (f"관측 {name}", _measurement(focus_variable, values["val"], unit)),
            (f"정상 참고 {name}", _measurement(focus_variable, values["ref"], unit)),
        ]
        if focus_variable != "reduction":
            metrics.append(("관측 압하율", _measurement("reduction", sample["reduction"]["val"], "%")))
        stops.append({"title": f"S{stand} · 스탠드 {stand}", "note": note, "metrics": metrics})
    stops.append({
        "title": "출측 · 두께계와 권취기",
        "note": "압연한 강판의 두께를 확인하고 코일로 다시 감습니다.",
        "metrics": [("출측 두께", _number(exit_["thickness"], "mm"))],
    })
    return stops


def show_mill_viewer(case, focus_stand, focus_variable):
    st.subheader("냉간압연 공정 3D 보기")
    st.caption("드래그로 회전하고, 설비를 클릭하거나 아래 위치 버튼을 눌러 수치를 확인하세요. 설비와 움직임은 교육용 모형입니다.")
    _viewer(data={"stops": _mill_stops(case, focus_variable), "initialStop": focus_stand}, key=f"mill_3d_{case['id']}")


def show_normal_mill_viewer(case):
    stage_key = f"stage_{case['id']}"
    viewer_key = f"normal_mill_3d_{case['id']}"
    stage = st.session_state.get(stage_key, 0)

    def record_stage():
        selected = st.session_state[viewer_key].get("stop")
        if type(selected) is int and 0 <= selected < len(STOP_NAMES):
            st.session_state[stage_key] = selected

    stops = _mill_stops(case, "reduction")
    for i, (stop, (_, note, prompt)) in enumerate(zip(stops, PROCESS_STAGES, strict=True)):
        if 1 <= i <= 5:
            stop["note"] = note
        if i == 3:
            prompt = prompt.replace("강판을 누르는 힘", "**강판을 누르는 힘**").replace(
                "롤을 돌리는 힘의 효과", "**롤을 돌리는 힘의 효과**"
            )
        stop["prompt"] = prompt
    st.subheader("3D로 따라가는 냉간압연")
    st.caption("드래그로 교육용 설비 모형을 둘러보고, 스탠드를 선택해 아래 코일 수치와 학습 체크리스트를 갱신하세요.")
    _viewer(
        data={"stops": stops, "initialStop": stage, "syncStop": True},
        key=viewer_key,
        default={"stop": stage},
        on_stop_change=record_stage,
    )
    return stage


def show_factory_mill_viewer(case, route, inputs):
    def record_visit():
        if st.session_state.get(PREVIEW_KEY, {}).get("view") == "mill":
            st.session_state.overview_zoomed = True

    st.subheader("제철소 3D 모형 (교육용)")
    st.caption("형산강과 영일만 수변을 참고한 교육용 모형입니다. 공정 버튼을 누르거나 제선부터 후처리까지 순서대로 재생해 보세요. "
               "[지형 참고](https://eol.jsc.nasa.gov/collections/earthfromspace/photoinfo.pl?PHOTO=ISS020-E-9011)")
    stops = _mill_stops(case, "reduction")
    tension = case.get("tension", ())
    if len(tension) == 6:
        stops[3]["metrics"].append(("S3 출측 · S4 입측 장력", tension_text(tension[3])))
    route_emphasis = {
        "제선": "고로에서 철광석을 환원", "제강": "전로에 산소를 불어넣어",
        "연주": "냉각·응고", "열연": "가열한 슬래브를 롤로 눌러",
        "산세": "스케일을 제거", "냉간압연": "제품에 필요한 두께로 줄입니다",
        "후처리": "아연층을 입힙니다",
    }
    route_stops = []
    for key, name, product, note in route:
        phrase = route_emphasis[name]
        note = note.replace(phrase, f"**{phrase}**", 1)
        route_stops.append({"title": name, "note": note, "metrics": [("투입", inputs[key]), ("산출", product)]})
    _viewer(
        data={
            "route": route_stops,
            "stops": stops,
            "initialStop": 0,
            "initialView": st.session_state.get(PREVIEW_KEY, {}).get("view", "factory"),
        },
        key=PREVIEW_KEY,
        default={"view": "factory"},
        on_view_change=record_visit,
    )
