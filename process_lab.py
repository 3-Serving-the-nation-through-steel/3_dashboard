"""Interactive overview of steel production and the five-stand cold mill."""
from html import escape

import streamlit as st

from data_utils import display_value
from factory_scene import FACTORY_CSS, FACTORY_JS, factory_markup
from mill_viewer import EMPHASIS_JS, show_factory_mill_viewer


# A representative blast-furnace to flat-steel route. Finishing depends on the product.
ROUTE = (
    ("iron", "제선", "용선(쇳물)", "모형에서는 철광석·코크스·석회석이 경사 레일을 따라 올라가 고로 상부 투입구로 들어갑니다. 고로에서 철광석을 환원해 액체 상태의 용선을 뽑아냅니다. 코크스는 열원과 환원제이고, 석회석은 불순물이 슬래그로 분리되는 데 쓰입니다."),
    ("steel", "제강", "용강", "용선과 고철을 넣은 전로에 산소를 불어넣어 탄소와 불순물을 줄입니다. 석회는 불순물이 슬래그로 분리되는 데 쓰입니다."),
    ("cast", "연주", "슬래브", "용강을 주형에 연속으로 부어 냉각·응고시킵니다. 넓고 두꺼운 판 모양으로 굳은 소재를 잘라 슬래브를 만듭니다."),
    ("hot", "열연", "열연 코일", "가열한 슬래브를 롤로 눌러 얇고 긴 띠로 만듭니다. 식힌 뒤 권취기에서 코일로 감습니다."),
    ("pickle", "산세", "산세 열연 코일", "열연 코일을 풀어 산세조로 보내 표면의 산화물층인 스케일을 제거합니다. 세척한 띠를 다시 감습니다."),
    ("cold", "냉간압연", "냉연 코일", "산세한 강판을 상온에 가까운 상태에서 다섯 스탠드에 통과시켜 제품에 필요한 두께로 줄입니다."),
    ("finish", "후처리", "아연도금 코일(예시)", "제품 용도에 따라 소둔이나 조질압연을 거칩니다. 도금 제품에는 내식성을 높이기 위해 아연층을 입힙니다."),
)
ROUTE_INPUTS = {
    "iron": "철광석·소결광 + 코크스 + 석회석",
    "steel": "용선 + 고철 + 산소 + 석회",
    "cast": "용강",
    "hot": "슬래브",
    "pickle": "열연 코일 + 산세액",
    "cold": "산세 열연 코일",
    "finish": "냉연 코일 + 아연(도금 예시)",
}

LINE = (
    ("pickle", "산세·헹굼", "표면 산화철 제거"),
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

MODULES = (
    ("motor", "전동기", "스탠드 옆 구동부", "전동기는 축을 통해 롤을 돌리는 힘을 전달합니다. 코일 데이터를 읽을 때는 같은 스탠드의 모터 출력과 토크를 함께 살펴보세요."),
    ("bearing", "베어링", "롤 축 양끝", "베어링은 롤 축을 받치고 하중을 지탱해 롤이 회전할 수 있게 합니다. 현장에서는 이 위치의 진동과 온도를 확인합니다. 이 예제에는 두 계측값이 없습니다."),
    ("work-roll", "작업롤", "강판 위아래에 닿는 롤", "두 작업롤이 강판에 직접 닿아 누르면서 두께를 줄입니다. 코일 분석에서는 작업롤 지름과 사용 이력도 살펴볼 수 있습니다."),
    ("reduction", "압하율", "같은 스탠드의 입측과 출측 사이", "강판 두께가 한 스탠드에서 줄어든 비율입니다. (입측 두께 − 출측 두께) ÷ 입측 두께 × 100으로 계산합니다. 2.00 mm에서 1.50 mm로 줄면 25%입니다."),
)


_MODULE_FIGURES = """
<svg class="module-figure equipment-figure" viewBox="0 0 324 142" role="img"
     aria-label="스탠드 전면 모식도. 오른쪽 전동기가 롤을 돌리고, 롤 축 양끝의 베어링이 롤을 받칩니다. 가운데 위아래 작업롤 사이로 강판이 지나갑니다.">
  <path class="guide-line" d="M54 23 L64 43 M122 23 V43 M263 23 V58 M35 113 V78"/>
  <path class="machine shaft" d="M48 60 H223 V76 H238 M48 94 H223 V76"/>
  <rect class="module-strip" x="27" y="74" width="188" height="6" rx="2"/>
  <g class="module-shape work-roll-shape">
    <rect x="74" y="46" width="111" height="28" rx="5"/>
    <rect x="74" y="80" width="111" height="28" rx="5"/>
  </g>
  <g class="module-shape bearing-shape">
    <rect x="54" y="49" width="20" height="22" rx="4"/><rect x="185" y="49" width="20" height="22" rx="4"/>
    <rect x="54" y="83" width="20" height="22" rx="4"/><rect x="185" y="83" width="20" height="22" rx="4"/>
  </g>
  <g class="module-shape motor-shape">
    <rect x="238" y="59" width="60" height="36" rx="8"/>
    <path d="M250 68 V86 M258 68 V86 M266 68 V86 M274 68 V86"/>
  </g>
  <text x="54" y="17" text-anchor="middle">베어링</text><text x="122" y="17" text-anchor="middle">작업롤</text>
  <text x="263" y="17" text-anchor="middle">전동기</text><text x="35" y="128" text-anchor="middle">강판</text>
</svg>
<svg class="module-figure reduction-figure" viewBox="0 0 324 142" role="img"
     aria-label="스탠드 옆면 모식도. 왼쪽 입측에서 들어온 두꺼운 강판이 두 작업롤 사이를 지나 오른쪽 출측에서 얇아집니다.">
  <circle class="machine drawn-roll" cx="162" cy="46" r="28"/>
  <circle class="machine drawn-roll" cx="162" cy="112" r="28"/>
  <path class="module-strip" d="M20 68 H100 Q129 68 154 75 H304 V83 H154 Q129 90 100 90 H20 Z"/>
  <path class="thickness-marker" d="M66 68 H75 M70.5 68 V90 M66 90 H75 M245 75 H254 M249.5 75 V83 M245 83 H254"/>
  <path class="guide-line" d="M70.5 66 V56 M249.5 74 V62"/>
  <text x="70" y="47" text-anchor="middle">입측 두께</text><text x="250" y="52" text-anchor="middle">출측 두께</text>
  <path class="direction" d="M26 103 H102 M96 97 L102 103 L96 109"/>
  <text x="26" y="122">강판 이동 방향</text>
</svg>
"""


def _line_position(item, index):
    kind, label, description = item
    if kind == "pickle":
        art = (
            '<i class="prep-art">'
            '<i class="bath acid"><b>산 처리</b></i>'
            '<i class="bath rinse"><b>물 헹굼</b></i>'
            '</i>'
        )
    elif kind in ("feed", "reel"):
        art = '<i class="reel-art"><i></i></i>'
    elif kind == "tension":
        art = '<i class="tension-art"><i></i></i>'
    elif kind == "gauge":
        art = '<i class="gauge-art"><i></i></i>'
    else:
        art = '<i class="stand-art"><i class="backup top"></i><i class="work upper"></i><i class="work lower"></i><i class="backup bottom"></i></i>'
    return (
        f'<button type="button" class="line-point point-{kind}" data-position="{index}" data-location="{kind}" aria-pressed="false">'
        f'<span class="pipe" aria-hidden="true">{art}<i class="metal"></i></span>'
        f'<strong>{escape(label)}</strong><small>{escape(description)}</small></button>'
    )


_HTML = """
<div class="process-lab">
""" + factory_markup(ROUTE) + """
  <section class="lab-detail" hidden aria-label="냉간압연 확대 시뮬레이션">
    <div class="detail-heading">
      <div><div class="eyebrow">표면 준비 → 연속식 냉간압연</div><h2 tabindex="-1">냉간압연 라인 확대</h2></div>
      <button type="button" class="overview-return">← 공장 전경으로</button>
    </div>
    <div class="track-guide"><span>선행 공정 · 산세</span><span>냉간압연 · 강판 이동 방향 →</span><span>하류 · 후처리</span></div>
    <div class="mill-track" role="group" aria-label="냉간압연 라인 위치 선택">
""" + "".join(_line_position(item, index) for index, item in enumerate(LINE)) + """
    </div>
    <div class="track-controls">
      <button type="button" class="prev" aria-label="이전 구간">◀ 이전</button>
      <button type="button" class="play">▶ 재생</button>
      <button type="button" class="next" aria-label="다음 구간">다음 ▶</button>
      <input type="range" class="scrub" min="0" max="1000" step="1" value="0" aria-label="재생 위치 (끌어서 이동)">
      <span class="step-counter"></span>
      <button type="button" class="reset">처음으로</button>
    </div>
    <div class="stage-readout" aria-live="polite">
      <div><strong class="stage-title"></strong><p class="stage-copy"></p></div>
      <div class="stage-fact"><span></span><strong></strong></div>
    </div>
    <section class="module-guide" data-topic="motor" aria-label="교육 모듈">
      <h3>교육 모듈 · 스탠드에서 위치 찾기</h3>
      <div class="module-buttons" role="group" aria-label="교육 모듈 선택">
""" + "".join(
    f'<button type="button" data-topic="{topic}" aria-pressed="{str(topic == "motor").lower()}">{label}</button>'
    for topic, label, _, _ in MODULES
) + """
      </div>
      <div class="module-body">
        <div class="module-visual">
          <div class="module-stand"></div>
""" + _MODULE_FIGURES + """
        </div>
        <div class="module-explanation" aria-live="polite">
""" + "".join(
    f'<div class="module-description" data-topic="{topic}"><strong>{location}</strong><p>{description}</p></div>'
    for topic, _, location, description in MODULES
) + """
          <div class="module-value" hidden></div>
        </div>
      </div>
    </section>
    <p class="fineprint">파란 띠는 강판입니다. 띠 두께와 이동 속도는 설명용이며, 수치는 합성 예제에서 가져왔습니다. 롤 구성과 설비 배치는 라인마다 다를 수 있습니다.</p>
  </section>
</div>
"""

_CSS = """
:host { color: var(--rw-ink); font-family: system-ui, 'Malgun Gothic', sans-serif; }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
.process-lab { display: grid; grid-template-columns: minmax(0,1fr); gap: 18px; }
.overview, .lab-detail { border: 1px solid var(--rw-line); border-radius: 18px; padding: clamp(15px,3vw,26px); background: var(--rw-surface); }
.eyebrow { color: var(--rw-accent); font-size: .78rem; font-weight: 750; letter-spacing: .035em; }
h2 { margin: 3px 0 7px; color: var(--rw-ink); font-size: clamp(1.35rem, 3vw, 1.9rem); line-height: 1.25; }
p { margin: 0; color: var(--rw-muted); font-size: .9rem; line-height: 1.6; }
button { font: inherit; color: inherit; cursor: pointer; }
button:focus-visible { outline: 3px solid var(--rw-accent); outline-offset: 3px; }
small { color: var(--rw-muted); font-size: .73rem; line-height: 1.35; }
.detail-heading, .track-guide, .track-controls { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
.overview-return, .track-controls button { border-radius: 8px; background: var(--rw-surface-raised); border: 1px solid var(--rw-line); padding: 7px 12px; font-size: .82rem; font-weight: 700; }
.track-controls .play { background: var(--rw-accent); color: var(--rw-accent-ink); border-color: var(--rw-accent); }
.track-guide { padding: 9px 2px; font-size: .75rem; font-weight: 650; color: var(--rw-muted); }
.mill-track { display: grid; grid-template-columns: minmax(138px,1.55fr) repeat(9,minmax(73px,1fr)); overflow-x: auto; width: 100%; padding: 5px 4px 9px; background: linear-gradient(180deg,var(--rw-surface-raised),var(--rw-bg)); border: 1px solid var(--rw-line); border-radius: 12px; }
.line-point { display: grid; align-content: start; justify-items: center; gap: 1px; border: 0; padding: 0 0 6px; position: relative; background: transparent; border-radius: 7px; min-width: 0; }
.line-point[aria-pressed=true] { background: var(--rw-active); box-shadow: inset 0 -3px var(--rw-accent); color: var(--rw-accent); }
.line-point strong { font-size: .8rem; }
.line-point small { min-height: 2em; }
.pipe { width: 100%; position: relative; height: 108px; display: grid; place-items: center; }
.stand-art { position: absolute; width: min(53px,78%); height: 91px; border: 3px solid #7894aa; border-radius: 9px; background: #344d5a; box-shadow: inset 0 0 0 2px #537282; }
.stand-art i { position: absolute; left: 50%; border-radius: 50%; transform: translateX(-50%); }
.backup { width: 24px; height: 24px; background: #6e8499; border: 2px solid #a9bfce; }
.backup.top { top: 2px; } .backup.bottom { bottom: 2px; }
.work { z-index: 2; width: 19px; height: 19px; background: conic-gradient(from 45deg,#d3e3eb 0 8%,#53748c 9% 49%,#d3e3eb 50% 58%,#53748c 59%); border: 2px solid #33556d; }
.work.upper { bottom: calc(50% + var(--strip-height,5px)/2); }
.work.lower { top: calc(50% + var(--strip-height,5px)/2); }
.is-playing .arrived .work { animation: spin 1s linear infinite reverse; }
.is-playing .arrived .work.lower { animation-direction: normal; }
@keyframes spin { from { transform: translateX(-50%) rotate(0deg); } to { transform: translateX(-50%) rotate(360deg); } }
.line-point[aria-pressed=true] .stand-art { border-color: var(--rw-accent); }
.line-point[aria-pressed=true] .stand-art::before, .line-point[aria-pressed=true] .stand-art::after {
    position: absolute; right: -13px; z-index: 2; color: var(--rw-warm); font: 800 15px/1 system-ui,sans-serif; }
.line-point[aria-pressed=true] .stand-art::before { content: '↓'; top: 15px; }
.line-point[aria-pressed=true] .stand-art::after { content: '↑'; bottom: 15px; }
.metal { height: var(--strip-height, 5px); width: 100%; position: absolute; top: 50%; left: 0; z-index: 3;
    transform: translateY(-50%); background: #b4c8d6; }
.arrived .metal { background: repeating-linear-gradient(90deg,#1285be 0 13px,#6ec3ed 13px 19px,#1285be 19px 24px); }
.line-point[aria-pressed=true] .metal { width: max(50%, var(--fill,50%)); }
.is-playing .arrived .metal { animation: move-strip .65s linear infinite; }
@keyframes move-strip { to { background-position: 24px 0; } }
.point-pickle { border-right: 1px dashed #96afc0; border-radius: 7px 0 0 7px; }
.point-pickle .metal, .point-pickle[aria-pressed=true] .metal {
    width: 100%; background: linear-gradient(90deg,#985538 0 23%,#8a6960 23%,#4890ad 54%,#1487bd 68%); }
.point-pickle .metal::before { content: ''; position: absolute; left: 0; top: 0; width: 40%; height: 100%;
    background: radial-gradient(circle at 4px 3px,#e8a771 0 1.4px,transparent 1.8px) 0 0/9px 6px; }
.point-pickle .prep-art { position: absolute; z-index: 4; inset: 41px 6px 28px; display: flex; gap: 5px; }
.bath { position: relative; flex: 1; align-self: end; height: 25px; border: 2px solid #557a93;
    border-top: 0; border-radius: 0 0 5px 5px; box-shadow: inset 0 -11px #c5a88e; }
.bath.rinse { box-shadow: inset 0 -11px #9ad2e5; }
.bath b { position: absolute; left: 0; right: 0; top: -28px; font-size: .64rem; font-style: normal; color: var(--rw-accent); }
.bath.acid b { color: var(--rw-warm); }
.bath.rinse::after { content: ''; position: absolute; inset: -9px 11% 10px; border-top: 2px solid #5a9cb6;
    background: repeating-linear-gradient(90deg,transparent 0 5px,#6cb2d0 5px 7px,transparent 7px 10px); }
.is-playing .point-pickle[aria-pressed=true] .bath.rinse::after { animation: rinse-water .7s linear infinite alternate; }
@keyframes rinse-water { to { opacity: .43; } }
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
.tension-art { width: 100%; position: absolute; top: 28px; z-index: 5; color: var(--rw-accent); font-style: normal; font-weight: 750; }
.tension-art::before { content: '←'; } .tension-art::after { content: '→'; }
.line-point[aria-pressed=true] .tension-art { color: #a0e8d2; letter-spacing: .16em; }
.track-controls { margin: 12px 0; justify-content: flex-start; }
.track-controls .scrub { flex: 1; min-width: 90px; accent-color: var(--rw-accent); cursor: pointer; }
.track-controls .scrub:focus-visible, .track-controls button:focus-visible { outline: 2px solid var(--rw-accent); outline-offset: 2px; }
.step-counter { color: var(--rw-muted); font-size: .8rem; }
.stage-readout { display: grid; grid-template-columns: minmax(0,2fr) minmax(0,1fr); gap: 14px; background: var(--rw-active); padding: 12px 14px; border-radius: 10px; }
.stage-title { color: var(--rw-accent); }
.stage-copy { margin-top: 3px; }
.stage-fact { padding-left: 12px; border-left: 1px solid var(--rw-line); display: grid; align-content: center; gap: 3px; }
.stage-fact span { font-size: .74rem; color: var(--rw-muted); }
.stage-fact strong { color: var(--rw-accent); overflow-wrap: anywhere; }
.module-guide { margin-top: 16px; padding: 14px; border: 1px solid var(--rw-line); border-radius: 12px; }
.module-guide h3 { margin: 0 0 10px; font-size: 1rem; }
.module-buttons { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
.module-buttons button { padding: 6px 12px; border: 1px solid var(--rw-line); border-radius: 7px; background: var(--rw-surface-raised); font-size: .83rem; font-weight: 700; }
.module-buttons button[aria-pressed=true] { background: var(--rw-accent); border-color: var(--rw-accent); color: var(--rw-accent-ink); }
.module-body { display: grid; align-items: center; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 14px; }
.module-visual { min-width: 0; background: var(--rw-surface-raised); padding: 9px; border-radius: 8px; }
.module-stand { font-size: .76rem; color: var(--rw-accent); font-weight: 750; }
.module-figure { display: block; width: min(100%, 340px); height: auto; margin: 0 auto; }
.module-figure text { fill: var(--rw-ink); font-size: 12px; font-weight: 650; }
.module-figure .machine, .module-figure .module-shape { fill: #465f70; stroke: #9bb2bf; stroke-width: 1.6; }
.module-figure .shaft, .module-figure .guide-line, .module-figure .direction, .module-figure .thickness-marker { fill: none; }
.module-figure .guide-line { stroke: #8da7b9; stroke-width: 1.3; }
.module-figure .direction, .module-figure .thickness-marker { stroke: var(--rw-accent); stroke-width: 1.8; }
.module-figure .module-strip { fill: var(--rw-accent); }
.module-guide[data-topic=motor] .motor-shape, .module-guide[data-topic=bearing] .bearing-shape,
.module-guide[data-topic=work-roll] .work-roll-shape { fill: #ad6a3b; stroke: var(--rw-warm); stroke-width: 2.2; }
.module-guide[data-topic=reduction] .thickness-marker { stroke: var(--rw-warm); stroke-width: 2.6; }
.module-guide[data-topic=reduction] .equipment-figure,
.module-guide:not([data-topic=reduction]) .reduction-figure { display: none; }
.module-description { display: none; }
.module-guide[data-topic=motor] .module-description[data-topic=motor],
.module-guide[data-topic=bearing] .module-description[data-topic=bearing],
.module-guide[data-topic=work-roll] .module-description[data-topic=work-roll],
.module-guide[data-topic=reduction] .module-description[data-topic=reduction] { display: block; }
.module-description p { margin-top: 4px; }
.module-value { margin-top: 8px; color: var(--rw-accent); font-size: .84rem; font-weight: 750; }
.fineprint { font-size: .76rem; margin-top: 9px; }
@media (max-width: 690px) {
    .stage-readout, .module-body { grid-template-columns: 1fr; }
    .stage-fact { padding: 7px 0 0; border-left: 0; border-top: 1px solid var(--rw-line); }
}
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }
""" + FACTORY_CSS

_JS = FACTORY_JS + EMPHASIS_JS + """
export default function({ parentElement, data, setTriggerValue }) {
    const get = selector => parentElement.querySelector(selector);
    const root = get('.process-lab');
    const points = [...root.querySelectorAll('.line-point')];
    const play = get('.play');
    const reset = get('.reset');
    const scrub = get('.scrub');
    const prev = get('.prev');
    const next = get('.next');
    const feed = get('.point-feed');
    const moduleGuide = get('.module-guide');
    const moduleButtons = [...moduleGuide.querySelectorAll('button[data-topic]')];
    const moduleStand = get('.module-stand');
    const moduleValue = get('.module-value');
    const firstStand = points.findIndex(point => point.dataset.location === 's1');
    const stepDuration = 3800;
    const total = points.length * stepDuration;
    let selected = -1;
    let elapsed = scrub.value / 1000 * total;
    let playing = false;
    let started = null;
    let frame;

    function paintModule() {
        const location = points[selected].dataset.location;
        const metrics = data.standValues[location];
        const value = metrics?.[moduleGuide.dataset.topic];
        moduleStand.textContent = metrics ? location.toUpperCase() + ' 스탠드 확대' : 'S1~S5 공통 구조';
        moduleValue.hidden = !value;
        moduleValue.textContent = value || '';
    }

    function paint() {
        const index = Math.min(points.length - 1, Math.floor(elapsed / stepDuration));
        scrub.value = Math.round(elapsed / total * 1000);
        points[index].style.setProperty('--fill', Math.max(50, (elapsed / stepDuration - index) * 100) + '%');
        feed.style.setProperty('--coil-scale', 1 - elapsed / total * .28);
        points.at(-1).style.setProperty('--coil-scale', .57 + elapsed / total * .43);
        if (selected === index) return;
        selected = index;
        points.forEach((point, i) => {
            point.classList.toggle('arrived', i <= index);
            point.setAttribute('aria-pressed', String(i === index));
        });
        const [title, copy, label, value] = data.steps[index];
        get('.step-counter').textContent = '[' + (index + 1) + '/' + points.length + ']';
        scrub.setAttribute('aria-valuetext', (index + 1) + '/' + points.length + ' 구간 · ' + data.steps[index][0]);
        prev.disabled = index === 0;
        next.disabled = index === points.length - 1;
        get('.stage-title').textContent = title;
        setEmphasizedText(get('.stage-copy'), copy);
        get('.stage-fact span').textContent = label;
        get('.stage-fact strong').textContent = value;
        paintModule();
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
    // UAT(정훈님): 재생 바를 끌어서 옮기고, 구간 단위로 다시 보거나 건너뛸 수 있게 합니다.
    const jump = step => {
        pause();
        elapsed = Math.max(0, Math.min(points.length - 1, step)) * stepDuration;
        paint();
        syncPlayer();
    };
    prev.onclick = () => jump(selected - 1);
    next.onclick = () => jump(selected + 1);
    scrub.oninput = () => {
        pause();
        elapsed = Math.min(total - 1, scrub.value / 1000 * total);
        paint();
        syncPlayer();
    };
    points.forEach((point, i) => {
        point.style.setProperty('--strip-height', data.strip[i] + 'px');
        point.onclick = () => { pause(); elapsed = i * stepDuration; paint(); syncPlayer(); };
    });
    moduleButtons.forEach(button => {
        button.onclick = () => {
            pause();
            moduleGuide.dataset.topic = button.dataset.topic;
            moduleButtons.forEach(item => item.setAttribute('aria-pressed', String(item === button)));
            if (data.standValues[points[selected].dataset.location]) {
                paintModule();
            } else {
                elapsed = firstStand * stepDuration;
                paint();
            }
        };
    });

    paint();
    return () => { disconnectCamera(); pause(); };
}
"""

_lab = st.components.v2.component("roll_watch_process_lab", html=_HTML, css=_CSS, js=_JS)


def show_process_lab(case):
    if not st.toggle("2D 공정 도해 보기", key="preview_use_diagram"):
        show_factory_mill_viewer(case, ROUTE, ROUTE_INPUTS)
        return

    entry = case["entry"]["thickness"]
    final = case["exit"]["thickness"]
    reductions = [display_value("reduction", stand["reduction"]["val"]) for stand in case["stands"]]
    physical = case.get("physical", [])
    stand_values = {}
    for index, stand in enumerate(case["stands"]):
        values = {"reduction": f"예제 압하율 {reductions[index]:.1f}%"}
        power = stand["motor_power"]["val"]
        if power is not None:
            values["motor"] = f"예제 모터 출력 {power:,.1f} kW"
        diameter = physical[index].get("work_roll_diam") if index < len(physical) else None
        if diameter is not None:
            values["work-roll"] = f"예제 작업롤 지름 {diameter:,.1f} mm"
        stand_values[f"s{index + 1}"] = values
    tension = case.get("tension", [])
    change = (entry - final) / entry * 100 if entry else 0
    steps = (
        ("산세에서 열연 강판 표면을 씻어요",
         "열연할 때 뜨거운 강판이 공기와 반응하면 표면에 산화철층인 스케일이 생깁니다. "
         "산세에서는 산성 용액으로 **스케일을 녹이고** 물로 헹궈 남은 산을 씻어 냅니다. "
         "깨끗해진 강판은 다음 공정의 **작업 롤 사이를 지나며 얇아집니다.**",
         "그림 속 표면 변화", "갈색 스케일 → 깨끗한 표면"),
        ("코일을 풀어 스트립을 보내요", "산세로 표면 스케일을 제거한 소재가 입측에 도착합니다. 풀림기에서 코일을 풀면 띠 모양의 스트립이 S1으로 들어갑니다.", "입측 두께", f"{entry:g} mm"),
        ("S1에서 처음으로 두께가 줄어요", "가운데 작업 롤 두 개가 강판을 잡아 끌면서 위아래에서 누릅니다. 바깥의 큰 지지 롤은 작업 롤이 휘는 것을 줄이는 역할을 합니다.", "S1 압하율", f"{reductions[0]:.1f}%"),
        ("S2에서 더 얇아져요", "S1을 지난 강판이 다음 롤 사이로 들어갑니다. S2 압하율의 기준은 S2에 들어오는 강판 두께입니다.", "S2 압하율", f"{reductions[1]:.1f}%"),
        ("S3에서는 두 힘을 구분해요", "롤이 강판을 **위아래로 누르는 힘은 압연력**입니다. 스탠드 사이에서 강판을 **진행 방향으로 당기는 힘은 장력**입니다.", "S3 압하율", f"{reductions[2]:.1f}%"),
        ("S3과 S4 사이에서 장력을 유지해요", "두 스탠드 사이에 걸친 같은 강판 구간입니다. 이 장력은 **S3에서는 출측, S4에서는 입측** 장력으로 읽습니다.", "S3 출측 = S4 입측", f"{tension[3]:,.0f} N" if len(tension) == 6 else "예제 수치 없음"),
        ("S4에서 목표 두께에 더 가까워져요", "남은 두께 감소를 뒤쪽 스탠드가 나눠 맡습니다. 여러 스탠드의 압하율은 입측이 각각 달라 단순히 더하면 안 됩니다.", "S4 압하율", f"{reductions[3]:.1f}%"),
        ("S5가 마지막 압연을 맡아요", "출측 두께에 도달하도록 마지막 롤 사이를 통과합니다. 롤 간격은 두께에 영향을 주는 조건 중 하나입니다.", "S5 압하율", f"{reductions[4]:.1f}%"),
        ("두께계에서 출측 두께를 확인해요", "압연을 마친 강판의 두께를 측정하고 제품의 목표값과 비교하는 위치입니다.", "예제 출측 두께", f"{final:g} mm"),
        ("권취기에서 강판을 다시 감아요", "길게 나온 강판이 두루마리 모양의 냉연 코일로 모입니다. 이후 용도에 맞는 후처리 공정으로 보낼 수 있습니다.", "입측 → 출측 두께 감소", f"{entry:g} → {final:g} mm ({change:.1f}%)"),
    )
    _lab(
        data={"steps": steps, "strip": [12, 12, 10, 8, 6, 6, 5, 4, 4, 4], "standValues": stand_values,
              "opened": st.session_state.get("overview_zoomed", False)},
        key="process_lab",
        on_opened_change=lambda: st.session_state.update(overview_zoomed=True),
    )
