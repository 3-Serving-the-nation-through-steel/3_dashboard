"""Interactive overview of steel production and the five-stand cold mill."""
from html import escape

import streamlit as st

from data_utils import display_value
from factory_scene import FACTORY_CSS, FACTORY_JS, factory_markup


ROUTE = (
    ("iron", "제선", "쇳물", "철광석에서 철을 얻어 액체 상태의 쇳물을 만듭니다."),
    ("steel", "제강", "용강", "쇳물의 탄소와 불순물을 줄여 목표 성분의 액체 강을 만듭니다."),
    ("cast", "연주", "슬래브", "액체 강을 연속으로 식혀 넓고 두꺼운 판 모양으로 굳힙니다."),
    ("hot", "열연", "열연 코일", "뜨거운 슬래브를 롤로 눌러 길게 편 뒤 코일로 감습니다."),
    ("pickle", "산세", "표면 산화물 제거", "열연에서 생긴 표면 산화물층인 스케일을 제거합니다."),
    ("cold", "냉간압연", "목표 두께", "강판을 여러 압연기에 통과시켜 제품에 필요한 두께로 줄입니다."),
    ("finish", "후처리", "용도별 강판", "제품 용도에 따라 소둔, 조질압연, 도금 등의 후공정을 거칩니다."),
)

LINE = (
    ("feed", "입측 코일", "풀림기에서 스트립 공급"),
    ("s1", "S1", "첫 압연기"),
    ("s2", "S2", "두 번째 압연기"),
    ("s3", "S3", "세 번째 압연기"),
    ("tension", "S3–S4 장력", "두 스탠드 사이 당김"),
    ("s4", "S4", "네 번째 압연기"),
    ("s5", "S5", "마지막 압연기"),
    ("gauge", "출측 두께계", "목표 두께와 비교"),
    ("reel", "권취기", "강판을 다시 감음"),
)


def _line_position(item, index):
    kind, label, description = item
    if kind in ("feed", "reel"):
        art = '<i class="reel-art"><i></i></i>'
    elif kind == "tension":
        art = '<i class="tension-art"><i></i></i>'
    elif kind == "gauge":
        art = '<i class="gauge-art"><i></i></i>'
    else:
        art = '<i class="stand-art"><i class="backup top"></i><i class="work upper"></i><i class="work lower"></i><i class="backup bottom"></i></i>'
    return (
        f'<button type="button" class="line-point point-{kind}" data-position="{index}" aria-pressed="false">'
        f'<span class="pipe" aria-hidden="true">{art}<i class="metal"></i></span>'
        f'<strong>{escape(label)}</strong><small>{escape(description)}</small></button>'
    )


_HTML = """
<div class="process-lab">
""" + factory_markup(ROUTE) + """
  <section class="lab-detail" hidden aria-label="냉간압연 확대 시뮬레이션">
    <div class="detail-heading">
      <div><div class="eyebrow">산세 후 · 연속식 냉간압연</div><h2 tabindex="-1">냉간압연 라인 확대</h2></div>
      <button type="button" class="overview-return">← 공장 전경으로</button>
    </div>
    <div class="track-guide"><span>상류 · 산세를 마친 소재</span><span>강판 이동 방향 →</span><span>하류 · 후처리</span></div>
    <div class="mill-track" role="group" aria-label="냉간압연 라인 위치 선택">
""" + "".join(_line_position(item, index) for index, item in enumerate(LINE)) + """
    </div>
    <div class="track-controls">
      <button type="button" class="play">▶ 재생</button>
      <button type="button" class="reset">처음으로</button>
      <progress max="1" value="0" aria-label="시뮬레이션 진행"></progress>
      <span class="step-counter"></span>
    </div>
    <div class="stage-readout" aria-live="polite">
      <div><strong class="stage-title"></strong><p class="stage-copy"></p></div>
      <div class="stage-fact"><span></span><strong></strong></div>
    </div>
    <p class="fineprint">파란 띠는 강판입니다. 띠 두께와 이동 속도는 설명용이며, 수치는 합성 예제에서 가져왔습니다. 롤 구성과 설비 배치는 라인마다 다를 수 있습니다.</p>
  </section>
</div>
"""

_CSS = """
:host { color: #142b40; font-family: system-ui, 'Malgun Gothic', sans-serif; }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
.process-lab { display: grid; grid-template-columns: minmax(0,1fr); gap: 18px; }
.overview, .lab-detail { border: 1px solid #d8e3ec; border-radius: 18px; padding: clamp(15px,3vw,26px); background: #f7fafc; }
.eyebrow { color: #295e81; font-size: .78rem; font-weight: 750; letter-spacing: .035em; }
h2 { margin: 3px 0 7px; color: #142b40; font-size: clamp(1.35rem, 3vw, 1.9rem); line-height: 1.25; }
p { margin: 0; color: #455e73; font-size: .9rem; line-height: 1.6; }
button { font: inherit; color: inherit; cursor: pointer; }
button:focus-visible { outline: 3px solid #137bbd; outline-offset: 3px; }
small { color: #4a657b; font-size: .73rem; line-height: 1.35; }
.lab-detail { background: white; }
.detail-heading, .track-guide, .track-controls { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
.overview-return, .track-controls button { border-radius: 8px; background: #f4f8fb; border: 1px solid #c9dbe8; padding: 7px 12px; font-size: .82rem; font-weight: 700; }
.track-controls .play { background: #175681; color: #fff; border-color: #175681; }
.track-guide { padding: 9px 2px; font-size: .75rem; font-weight: 650; color: #4a657e; }
.mill-track { display: grid; grid-template-columns: repeat(9,minmax(73px,1fr)); overflow-x: auto; width: 100%; padding: 5px 4px 9px; background: linear-gradient(180deg,#eef5fa,#f9fbfd); border: 1px solid #dee9f0; border-radius: 12px; }
.line-point { display: grid; align-content: start; justify-items: center; gap: 1px; border: 0; padding: 0 0 6px; position: relative; background: transparent; border-radius: 7px; min-width: 0; }
.line-point[aria-pressed=true] { background: #dceefb; box-shadow: inset 0 -3px #2a7fb3; color: #16537a; }
.line-point strong { font-size: .8rem; }
.line-point small { min-height: 2em; }
.pipe { width: 100%; position: relative; height: 108px; display: grid; place-items: center; }
.stand-art { position: absolute; width: min(53px,78%); height: 91px; border: 3px solid #7894aa; border-radius: 9px; background: #e3ecf4; box-shadow: inset 0 0 0 2px #f5f9fc; }
.stand-art i { position: absolute; left: 50%; border-radius: 50%; transform: translateX(-50%); }
.backup { width: 24px; height: 24px; background: #6e8499; border: 2px solid #a9bfce; }
.backup.top { top: 2px; } .backup.bottom { bottom: 2px; }
.work { z-index: 2; width: 19px; height: 19px; background: conic-gradient(from 45deg,#d3e3eb 0 8%,#53748c 9% 49%,#d3e3eb 50% 58%,#53748c 59%); border: 2px solid #33556d; }
.work.upper { bottom: calc(50% + var(--strip-height,5px)/2); }
.work.lower { top: calc(50% + var(--strip-height,5px)/2); }
.is-playing .arrived .work { animation: spin 1s linear infinite reverse; }
.is-playing .arrived .work.lower { animation-direction: normal; }
@keyframes spin { from { transform: translateX(-50%) rotate(0deg); } to { transform: translateX(-50%) rotate(360deg); } }
.line-point[aria-pressed=true] .stand-art { border-color: #287aac; }
.line-point[aria-pressed=true] .stand-art::before, .line-point[aria-pressed=true] .stand-art::after {
    position: absolute; right: -13px; z-index: 2; color: #9f4a15; font: 800 15px/1 system-ui,sans-serif; }
.line-point[aria-pressed=true] .stand-art::before { content: '↓'; top: 15px; }
.line-point[aria-pressed=true] .stand-art::after { content: '↑'; bottom: 15px; }
.metal { height: var(--strip-height, 5px); width: 100%; position: absolute; top: 50%; left: 0; z-index: 3;
    transform: translateY(-50%); background: #b4c8d6; }
.arrived .metal { background: repeating-linear-gradient(90deg,#1285be 0 13px,#6ec3ed 13px 19px,#1285be 19px 24px); }
.line-point[aria-pressed=true] .metal { width: max(50%, var(--fill,50%)); }
.is-playing .arrived .metal { animation: move-strip .65s linear infinite; }
@keyframes move-strip { to { background-position: 24px 0; } }
.reel-art { height: 48px; width: 48px; z-index: 4; position: relative; background: #6c8fa8;
    background: repeating-radial-gradient(circle,#375774 0 2px,#9ab5c8 3px 5px,#63859e 6px 7px); border: 3px solid #405f79;
    border-radius: 50%; transform: scale(var(--coil-scale,1)); transition: transform .3s ease; }
.reel-art i { position: absolute; inset: 7px; border-radius: 50%; border-right: 2px solid #d5e5ee; }
.is-playing .arrived .reel-art i { animation: spin-reel 1.2s linear infinite; }
@keyframes spin-reel { to { transform: rotate(360deg); } }
.gauge-art { position: absolute; z-index: 4; width: 43px; height: 58px; border: 5px solid #7099b0; border-left: 0; border-radius: 6px; }
.gauge-art::before, .gauge-art::after { content: ''; position: absolute; width: 12px; height: 8px; background: #375d76; left: -2px; border-radius: 3px; }
.gauge-art::before { top: 0; } .gauge-art::after { bottom: 0; }
.gauge-art i { position: absolute; left: 3px; top: 10px; bottom: 10px; border-left: 2px dashed #2e977d; }
.line-point[aria-pressed=true] .gauge-art i { border-left: 3px solid #007c63; box-shadow: 0 0 7px #49c9a0; }
.tension-art { width: 100%; position: absolute; top: 28px; z-index: 5; color: #2c6e74; font-style: normal; font-weight: 750; }
.tension-art::before { content: '←'; } .tension-art::after { content: '→'; }
.line-point[aria-pressed=true] .tension-art { color: #008367; letter-spacing: .16em; }
.track-controls { margin: 12px 0; justify-content: flex-start; }
.track-controls progress { flex: 1; min-width: 65px; accent-color: #227dae; }
.step-counter { color: #4b6278; font-size: .8rem; }
.stage-readout { display: grid; grid-template-columns: minmax(0,2fr) minmax(0,1fr); gap: 14px; background: #eaf4fc; padding: 12px 14px; border-radius: 10px; }
.stage-title { color: #164d74; }
.stage-copy { margin-top: 3px; }
.stage-fact { padding-left: 12px; border-left: 1px solid #c4ddeb; display: grid; align-content: center; gap: 3px; }
.stage-fact span { font-size: .74rem; color: #45647d; }
.stage-fact strong { color: #164d74; overflow-wrap: anywhere; }
.fineprint { font-size: .76rem; margin-top: 9px; }
@media (max-width: 690px) {
    .stage-readout { grid-template-columns: 1fr; }
    .stage-fact { padding: 7px 0 0; border-left: 0; border-top: 1px solid #c4ddeb; }
}
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }
""" + FACTORY_CSS

_JS = FACTORY_JS + """
export default function({ parentElement, data, setTriggerValue }) {
    const get = selector => parentElement.querySelector(selector);
    const root = get('.process-lab');
    const points = [...root.querySelectorAll('.line-point')];
    const play = get('.play');
    const reset = get('.reset');
    const progress = get('progress');
    const stepDuration = 3800;
    const total = points.length * stepDuration;
    let selected = -1;
    let elapsed = progress.value * total;
    let playing = false;
    let started = null;
    let frame;

    function paint() {
        const index = Math.min(points.length - 1, Math.floor(elapsed / stepDuration));
        progress.value = elapsed / total;
        points[index].style.setProperty('--fill', Math.max(50, (elapsed / stepDuration - index) * 100) + '%');
        points[0].style.setProperty('--coil-scale', 1 - elapsed / total * .28);
        points.at(-1).style.setProperty('--coil-scale', .57 + elapsed / total * .43);
        if (selected === index) return;
        selected = index;
        points.forEach((point, i) => {
            point.classList.toggle('arrived', i <= index);
            point.setAttribute('aria-pressed', String(i === index));
        });
        const [title, copy, label, value] = data.steps[index];
        get('.step-counter').textContent = (index + 1) + ' / ' + points.length;
        get('.stage-title').textContent = title;
        get('.stage-copy').textContent = copy;
        get('.stage-fact span').textContent = label;
        get('.stage-fact strong').textContent = value;
        const track = get('.mill-track');
        if (track.scrollWidth > track.clientWidth) {
            track.scrollLeft = points[index].offsetLeft - points[0].offsetLeft - track.clientWidth / 2 + points[index].offsetWidth / 2;
        }
    }

    function syncPlayer() {
        root.classList.toggle('is-playing', playing);
        play.textContent = playing ? 'Ⅱ 일시정지' : elapsed >= total ? '↻ 다시 재생' : '▶ 재생';
    }

    function pause() {
        cancelAnimationFrame(frame);
        playing = false;
        started = null;
        syncPlayer();
    }

    function tick(now) {
        if (started === null) started = now - elapsed;
        elapsed = Math.min(total, now - started);
        paint();
        if (elapsed >= total) pause();
        else frame = requestAnimationFrame(tick);
    }

    const disconnectCamera = wireCamera({
        root, parentElement,
        onEnter: () => {
            selected = -1;
            paint();
            if (!data.opened) setTriggerValue('opened', true);
        },
        onReturn: pause,
    });
    play.onclick = () => {
        if (playing) { pause(); return; }
        if (elapsed >= total) elapsed = 0;
        playing = true;
        frame = requestAnimationFrame(tick);
        syncPlayer();
    };
    reset.onclick = () => { pause(); elapsed = 0; paint(); syncPlayer(); };
    points.forEach((point, i) => {
        point.style.setProperty('--strip-height', data.strip[i] + 'px');
        point.onclick = () => { pause(); elapsed = i * stepDuration; paint(); syncPlayer(); };
    });

    paint();
    return () => { disconnectCamera(); pause(); };
}
"""

_lab = st.components.v2.component("roll_watch_process_lab", html=_HTML, css=_CSS, js=_JS)


def show_process_lab(case):
    entry = case["entry"]["thickness"]
    final = case["exit"]["thickness"]
    reductions = [display_value("reduction", stand["reduction"]["val"]) for stand in case["stands"]]
    tension = case.get("tension", [])
    change = (entry - final) / entry * 100 if entry else 0
    steps = (
        ("코일을 풀어 스트립을 보내요", "산세로 표면 스케일을 제거한 소재가 입측에 도착합니다. 풀림기에서 코일을 풀면 띠 모양의 스트립이 S1으로 들어갑니다.", "입측 두께", f"{entry:g} mm"),
        ("S1에서 처음으로 두께가 줄어요", "가운데 작업 롤 두 개가 강판을 잡아 끌면서 위아래에서 누릅니다. 바깥의 큰 지지 롤은 작업 롤이 휘는 것을 줄이는 역할을 합니다.", "S1 압하율", f"{reductions[0]:.1f}%"),
        ("S2에서 더 얇아져요", "S1을 지난 강판이 다음 롤 사이로 들어갑니다. S2 압하율의 기준은 S2에 들어오는 강판 두께입니다.", "S2 압하율", f"{reductions[1]:.1f}%"),
        ("S3에서는 두 힘을 구분해요", "롤이 강판을 위아래로 누르는 힘은 압연력입니다. 스탠드 사이에서 강판을 진행 방향으로 당기는 힘은 장력입니다.", "S3 압하율", f"{reductions[2]:.1f}%"),
        ("S3과 S4 사이에서 장력을 유지해요", "두 스탠드 사이에 걸친 같은 강판 구간입니다. 이 장력은 S3에서는 출측, S4에서는 입측 장력으로 읽습니다.", "S3 출측 = S4 입측", f"{tension[3]:,.0f} N" if len(tension) == 6 else "예제 수치 없음"),
        ("S4에서 목표 두께에 더 가까워져요", "남은 두께 감소를 뒤쪽 스탠드가 나눠 맡습니다. 여러 스탠드의 압하율은 입측이 각각 달라 단순히 더하면 안 됩니다.", "S4 압하율", f"{reductions[3]:.1f}%"),
        ("S5가 마지막 압연을 맡아요", "출측 두께에 도달하도록 마지막 롤 사이를 통과합니다. 롤 간격은 두께에 영향을 주는 조건 중 하나입니다.", "S5 압하율", f"{reductions[4]:.1f}%"),
        ("두께계에서 출측 두께를 확인해요", "압연을 마친 강판의 두께를 측정하고 제품의 목표값과 비교하는 위치입니다.", "예제 출측 두께", f"{final:g} mm"),
        ("권취기에서 강판을 다시 감아요", "길게 나온 강판이 두루마리 모양의 냉연 코일로 모입니다. 이후 용도에 맞는 후처리 공정으로 보낼 수 있습니다.", "입측 → 출측 두께 감소", f"{entry:g} → {final:g} mm ({change:.1f}%)"),
    )
    _lab(
        data={"steps": steps, "strip": [12, 10, 8, 6, 6, 5, 4, 4, 4],
              "opened": st.session_state.get("overview_zoomed", False)},
        key="process_lab",
        on_opened_change=lambda: st.session_state.update(overview_zoomed=True),
    )
