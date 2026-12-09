"""강판 이동 경로와 공정 위치 선택을 한 그림에 표시합니다."""

import streamlit as st


_STAGE_NAMES = ("입측", "스탠드 1", "스탠드 2", "스탠드 3", "스탠드 4", "스탠드 5", "출측")
# 모식도에서만 사용하는 단면 높이입니다.
_STRIP_HALVES = (7, 5.9, 4.8, 3.9, 3.2, 2.5)
_PREVIEW_SECONDS = 24
_PREVIEW_CAPTIONS = (
    ("입측에서 코일을 풉니다", "두루마리처럼 감겨 있던 강판이 길게 풀립니다. 이 띠 모양의 강판을 스트립이라고 부릅니다."),
    ("스탠드 1에서 처음으로 누릅니다", "위아래로 회전하는 작업 롤 사이로 강판이 지나갑니다. 롤이 누르는 힘으로 강판이 얇아집니다."),
    ("스탠드 2가 이어서 누릅니다", "이미 한 번 얇아진 강판이 두 번째 압연기로 곧장 들어갑니다. 각 압연기를 스탠드라고 부릅니다."),
    ("스탠드 3에서도 강판은 계속 움직입니다", "같은 강판이 여러 스탠드를 연속으로 지나갑니다. 강판의 이동 방향을 따라가 보세요."),
    ("스탠드 4에서 목표 두께에 가까워집니다", "두께를 줄이는 작업을 다섯 스탠드가 나눠 맡습니다. 강판 그림의 파란 띠가 점차 가늘어집니다."),
    ("스탠드 5가 마지막 압연을 맡습니다", "강판이 마지막 롤을 지나며 최종 두께에 도달합니다. 입측과 출측에 표시한 두께를 비교해 보세요."),
    ("출측에서 강판을 다시 감습니다", "다섯 스탠드를 통과한 강판이 감기면서 출측 코일이 됩니다."),
)


def _stage_markup(index, name):
    before = _STRIP_HALVES[max(0, index - 1)]
    after = _STRIP_HALVES[min(index, len(_STRIP_HALVES) - 1)]
    endpoint = {0: "entry", len(_STAGE_NAMES) - 1: "exit"}.get(index)
    if endpoint:
        equipment = '<span class="mill-coil"></span>'
        measure = f'<span class="mill-measure" data-measure="{endpoint}" aria-hidden="true"></span>'
    else:
        equipment = (
            '<span class="mill-frame"></span>'
            '<span class="mill-roll mill-roll-upper"></span>'
            '<span class="mill-roll mill-roll-lower"></span>'
        )
        measure = ""
    return f"""
    <button type="button" class="mill-stage" data-stage="{index}" aria-pressed="false"
        style="--before:{before}px;--after:{after}px">
        <span class="mill-name">{name}</span>
        <span class="mill-equipment" aria-hidden="true">
            {equipment}<span class="mill-strip"></span>
        </span>
        {measure}
    </button>
    """


_HTML = f"""
<div class="mill">
    <div class="mill-direction" aria-hidden="true">
        강판 이동 방향<span class="mill-direction-line"></span>
    </div>
    <div class="mill-stages" role="group" aria-label="냉간압연 공정 위치 선택">
        {''.join(_stage_markup(index, name) for index, name in enumerate(_STAGE_NAMES))}
    </div>
    <div class="mill-playback" hidden>
        <div class="mill-playback-controls">
            <button type="button" class="mill-play">재생</button>
            <button type="button" class="mill-rewind">처음으로</button>
            <progress class="mill-progress" max="100" value="0" aria-label="시뮬레이션 재생 진행률"></progress>
            <span class="mill-clock" aria-hidden="true"></span>
        </div>
        <div class="mill-narration" role="status">
            <strong class="mill-narration-title"></strong>
            <p class="mill-narration-text"></p>
        </div>
    </div>
</div>
"""

_CSS = """
.mill {
    --ink: var(--rw-ink);
    --muted: var(--rw-muted);
    --line: var(--rw-line);
    --metal: #8fa7b6;
    --accent: var(--rw-accent);
    --active: var(--rw-active);
    --hover: var(--rw-surface-raised);
    box-sizing: border-box;
    width: 100%;
    padding: clamp(8px, 2vw, 22px);
    border: 1px solid var(--line);
    border-radius: 16px;
    background: var(--rw-surface);
    color: var(--ink);
    font-family: var(--st-font, sans-serif);
}
.mill-direction {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 0 4px;
    margin-bottom: 14px;
    color: var(--muted);
    font-size: .76rem;
    font-weight: 600;
}
.mill-direction-line {
    position: relative;
    height: 1px;
    flex: 1;
    background: #78919e;
}
.mill-direction-line::after {
    content: "";
    position: absolute;
    top: -2px;
    right: 0;
    width: 4px;
    height: 4px;
    border-top: 1px solid #78919e;
    border-right: 1px solid #78919e;
    transform: rotate(45deg);
}
.mill-stages {
    display: grid;
    grid-template-columns: repeat(7, minmax(0, 1fr));
}
.mill-stage {
    position: relative;
    isolation: isolate;
    display: grid;
    grid-template-rows: 24px clamp(57px, 7vw, 84px) 16px;
    padding: 8px 0 6px;
    min-width: 0;
    border: 0;
    border-radius: 10px;
    background: transparent;
    color: var(--ink);
    font: inherit;
    text-align: center;
    cursor: pointer;
}
.mill-stage::before {
    content: "";
    position: absolute;
    z-index: -1;
    inset: 0 3px;
    border: 1px solid transparent;
    border-radius: 10px;
    pointer-events: none;
}
.mill-stage:hover::before { background: var(--hover); }
.mill-stage[aria-pressed="true"]::before {
    border-color: #4b998c;
    background: var(--active);
}
.mill-stage:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: -2px;
}
.mill-name {
    align-self: center;
    color: var(--muted);
    font-size: clamp(.61rem, 1.55vw, .91rem);
    font-weight: 680;
    white-space: nowrap;
}
.mill-stage[aria-pressed="true"] .mill-name { color: var(--accent); }
.mill-equipment {
    --roll-size: clamp(11px, 2.25vw, 26px);
    position: relative;
    display: block;
    width: 100%;
}
.mill-frame {
    position: absolute;
    inset: 8% 24%;
    border: 1px solid #637e8f;
    border-radius: 7px;
    background: #2a414e;
}
.mill-stage[aria-pressed="true"] .mill-frame {
    border-color: #4b998c;
    background: #264b51;
}
.mill-roll,
.mill-coil {
    box-sizing: border-box;
    position: absolute;
    left: 50%;
    aspect-ratio: 1;
    transform: translate(-50%, -50%);
    border-radius: 50%;
}
.mill-roll {
    width: var(--roll-size);
    border: 1px solid var(--metal);
    background: #506c7e;
}
.mill-roll-upper { top: calc(50% - var(--after) - var(--roll-size) / 2); }
.mill-roll-lower { top: calc(50% + var(--after) + var(--roll-size) / 2); }
.mill-coil {
    top: 50%;
    z-index: 2;
    width: clamp(19px, 52%, 47px);
    border: 2px solid var(--metal);
    background: #3b5969;
}
.mill-coil::after {
    content: "";
    position: absolute;
    inset: 25%;
    border: 1px solid var(--metal);
    border-radius: 50%;
    background: var(--rw-surface);
}
.mill-strip {
    position: absolute;
    z-index: 1;
    inset: 0;
    background: #617d8b;
    clip-path: polygon(0 calc(50% - var(--before)), 100% calc(50% - var(--after)),
        100% calc(50% + var(--after)), 0 calc(50% + var(--before)));
}
.mill-stage[data-traversed] .mill-strip { background: var(--accent); }
.mill-stage:first-child .mill-strip { left: 50%; }
.mill-stage:last-child .mill-strip { right: 50%; }
.mill-measure {
    color: var(--muted);
    align-self: center;
    font-size: clamp(.58rem, 1.4vw, .79rem);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
}
.mill-playback[hidden] { display: none; }
.mill-playback-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-top: 16px;
    padding-top: 14px;
    border-top: 1px solid var(--line);
}
.mill-play,
.mill-rewind {
    padding: 7px 13px;
    min-height: 40px;
    border: 1px solid var(--line);
    border-radius: 8px;
    font: inherit;
    font-size: .8rem;
    font-weight: 650;
    cursor: pointer;
}
.mill-play { min-width: 6rem; color: var(--rw-accent-ink); background: var(--accent); border-color: var(--accent); }
.mill-rewind { color: var(--ink); background: var(--rw-surface); }
.mill-rewind:disabled { opacity: .48; cursor: default; }
.mill-play:focus-visible,
.mill-rewind:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.mill-progress { flex: 1; min-width: 45px; height: 7px; accent-color: var(--accent); }
.mill-clock { white-space: nowrap; font-size: .72rem; font-variant-numeric: tabular-nums; color: var(--muted); }
.mill-narration {
    min-height: 4.9rem;
    margin-top: 12px;
    padding: 12px;
    border-radius: 9px;
    background: var(--rw-surface-raised);
}
.mill-narration-title { display: block; font-size: .94rem; }
.mill-narration-text { margin: 5px 0 0; color: var(--muted); line-height: 1.5; font-size: .85rem; }
.mill[data-preview] .mill-strip { background: #617d8b; }
.mill[data-preview] .mill-strip::after {
    position: absolute;
    content: "";
    inset: 0 auto 0 0;
    width: var(--sheet-fill, 0%);
    background: var(--accent);
}
.mill[data-preview] .mill-coil { transform: translate(-50%, -50%) scale(var(--coil-scale, 1)); }
.mill[data-preview] .mill-roll::after {
    position: absolute;
    content: "";
    inset: 16%;
    border-radius: 50%;
    background: conic-gradient(var(--metal) 0 24deg, transparent 24deg 360deg);
}
@keyframes rolling-work-roll { to { transform: rotate(1turn); } }
@media (prefers-reduced-motion: no-preference) {
    .mill[data-playing] .mill-roll::after { animation: rolling-work-roll 1.35s linear infinite; }
    .mill[data-playing] .mill-roll-upper::after { animation-direction: reverse; }
}
@media (max-width: 500px) {
    .mill-direction { margin-bottom: 9px; }
    .mill-stage::before { inset-inline: 1px; }
    .mill-frame { inset-inline: 18%; }
}
"""

_JS = """
function previewMill(root, stages, preview, markSelection) {
    const controls = root.querySelector('.mill-playback');
    const play = controls.querySelector('.mill-play');
    const rewind = controls.querySelector('.mill-rewind');
    const progress = controls.querySelector('.mill-progress');
    const clock = controls.querySelector('.mill-clock');
    const title = controls.querySelector('.mill-narration-title');
    const description = controls.querySelector('.mill-narration-text');
    const duration = preview.seconds * 1000;
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let elapsed = 0;
    let lastTime = null;
    let frame = 0;
    let playing = false;
    let currentStage = -1;

    function paint() {
        const ratio = elapsed / duration;
        const position = ratio * stages.length;
        const index = Math.min(stages.length - 1, Math.floor(position));
        if (index !== currentStage) {
            currentStage = index;
            markSelection(index);
            [title.textContent, description.textContent] = preview.captions[index];
        }
        const motionPosition = reduceMotion && ratio < 1 ? index : position;
        for (let i = 0; i < stages.length; i++) {
            const portion = Math.max(0, Math.min(1, motionPosition - i));
            stages[i].style.setProperty('--sheet-fill', `${portion * 100}%`);
        }
        stages[0].style.setProperty('--coil-scale', 1 - 0.35 * motionPosition / stages.length);
        const winding = Math.max(0, motionPosition - (stages.length - 1));
        stages[stages.length - 1].style.setProperty('--coil-scale', 0.45 + 0.55 * winding);
        progress.value = ratio * 100;
        const timeLabel = `${Math.floor(elapsed / 1000)}초 / ${preview.seconds}초`;
        if (clock.textContent !== timeLabel) clock.textContent = timeLabel;
    }

    function updateControls() {
        root.toggleAttribute('data-playing', playing);
        play.textContent = playing ? '일시정지' : elapsed >= duration ? '다시 재생' : '재생';
        rewind.disabled = elapsed === 0;
    }

    function pause() {
        cancelAnimationFrame(frame);
        playing = false;
        lastTime = null;
    }

    function step(time) {
        elapsed = Math.min(duration, elapsed + (lastTime === null ? 0 : time - lastTime));
        lastTime = time;
        paint();
        if (elapsed < duration) {
            if (rewind.disabled && elapsed > 0) rewind.disabled = false;
            frame = requestAnimationFrame(step);
        } else {
            pause();
            updateControls();
        }
    }

    play.onclick = () => {
        if (playing) {
            pause();
        } else {
            if (elapsed >= duration) elapsed = 0;
            playing = true;
            frame = requestAnimationFrame(step);
            paint();
        }
        updateControls();
    };
    rewind.onclick = () => {
        pause();
        elapsed = 0;
        paint();
        updateControls();
    };
    stages.forEach((button, index) => {
        button.onclick = () => {
            pause();
            elapsed = Math.ceil(duration * index / stages.length);
            paint();
            updateControls();
        };
    });

    root.setAttribute('data-preview', '');
    controls.hidden = false;
    paint();
    updateControls();
    return pause;
}

export default function({ parentElement, data, setTriggerValue }) {
    const stages = [...parentElement.querySelectorAll('.mill-stage')];
    let selected = data.stage;

    function markSelection(stage) {
        stages.forEach((button, index) => {
            button.setAttribute('aria-pressed', String(index === stage));
            button.toggleAttribute('data-traversed', index <= stage);
        });
    }

    parentElement.querySelector('[data-measure="entry"]').textContent = data.entry;
    parentElement.querySelector('[data-measure="exit"]').textContent = data.exit;
    if (data.short_labels) {
        for (const button of stages.slice(1, -1)) {
            button.querySelector('.mill-name').textContent = 'S' + button.dataset.stage;
        }
    }
    if (data.preview) {
        return previewMill(parentElement.querySelector('.mill'), stages, data.preview, markSelection);
    }
    markSelection(selected);
    stages.forEach((button, index) => {
        button.onclick = () => {
            if (index === selected) return;
            selected = index;
            markSelection(selected);
            setTriggerValue('stage', index);
        };
    });
}
"""

mill_diagram = st.components.v2.component("roll_watch_mill", html=_HTML, css=_CSS, js=_JS)


def show_mill_preview(case):
    mill_diagram(
        data={
            "stage": 0,
            "entry": f"{case['entry']['thickness']:g} mm",
            "exit": f"{case['exit']['thickness']:g} mm",
            "preview": {"seconds": _PREVIEW_SECONDS, "captions": _PREVIEW_CAPTIONS},
        },
        key="cold_rolling_preview",
    )
