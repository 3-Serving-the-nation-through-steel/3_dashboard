"""ROLL WATCH 냉간압연 공정 학습 앱."""
from importlib import reload
from os import getenv
from pathlib import Path
import sqlite3
from uuid import uuid4

import altair as alt
import pandas as pd
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

import db_bridge

# An already running Streamlit process can retain the previous bridge on a script rerun.
if not hasattr(db_bridge, "case_materials"):
    reload(db_bridge)

import case_journey
import process_lab

if not hasattr(case_journey, "show_preview_guide"):
    reload(case_journey)
if not hasattr(process_lab, "MODULES"):
    reload(process_lab)

from data_utils import (
    load_cases, display_value, normal_progress, label_names, focus_observation, source_label,
    VARIABLES, CLASS_NAMES,
)
from glossary import PROCESS_TERMS, VARIABLE_GUIDE, VARIABLE_GUIDE_EMPHASIS
from learning import (
    RESERVED_CASE_IDS, show_analysis_example, show_analysis_question, show_assessment,
    show_assessment_results, show_judgment_practice, show_learning_goals, show_observation_numbers,
)
from mill_diagram import mill_diagram
from mill_viewer import show_mill_viewer, show_normal_mill_viewer
from study_tools import checkpoint, show_basic_terms, show_glossary, show_question_helper
from db_bridge import BASE as DB_DIRECTORY, load_service_cases
from course_quiz import complete as course_quiz_complete, load_course_responses, show_course_quiz
from records_db import RecordsError, open_study, report_submission_id
from study_session import (
    continue_from_records, record_case_visit, refresh_assessments, remembered_selectbox, require_study, save_progress,
    show_study_controls,
)
from trainer_access import active_trainer, trainer_accounts
from trainer_dashboard import show_trainer_dashboard


@st.cache_data
def service_cases(path, assessment_ids, file_version, preview_candidates):
    # The file's modification time invalidates the cache when a local build is replaced.
    return load_service_cases(path, assessment_ids, preview_candidates=preview_candidates)


def candidate_preview_enabled():
    try:
        return st.secrets.get("service_preview", {}).get("preview_candidates") is True
    except StreamlitSecretNotFoundError:
        return False

st.set_page_config(page_title="ROLL WATCH | 냉간압연 공정 학습", layout="wide", page_icon="🏭")
st.html(Path(__file__).with_name("theme.css"))
st.html(Path(__file__).with_name("theme_picker.html"), unsafe_allow_javascript=True)
require_login = getenv("ROLL_WATCH_REQUIRE_LOGIN") == "1"
service_path = DB_DIRECTORY / "service.db"
try:
    records_store = open_study(DB_DIRECTORY / "learning_records.db", seed_path=DB_DIRECTORY / "local.db")
except RecordsError as exc:
    st.error(str(exc))
    st.stop()
accounts = trainer_accounts()
trainer = active_trainer(accounts)
if trainer:
    show_trainer_dashboard(records_store, trainer)
    st.stop()
records = require_study(records_store, accounts)
sqlite_mode = service_path.exists() and getenv("ROLL_WATCH_USE_SQLITE") != "0"
local_study = records if sqlite_mode else None
try:
    data = (service_cases(
        service_path, tuple(sorted(RESERVED_CASE_IDS)), service_path.stat().st_mtime_ns,
        candidate_preview_enabled(),
    ) if sqlite_mode else load_cases())
except (OSError, UnicodeError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
    st.error(f"데이터 파일을 확인하세요: {exc}")
    st.stop()

cases = {case["id"]: case for case in data["cases"]}
journey_cases = {case_id: cases[case_id] for case_id in data.get("journey_case_ids", ())}
# Stand-by-stand practice needs a complete reference. A~E can also use observation-only cases.
practice_cases = {
    case_id: case for case_id, case in cases.items()
    if case_id not in RESERVED_CASE_IDS and case.get("module_id", 0) in (0, 1)
    and case.get("has_full_baseline", True)
    and (case.get("eval_scheme", "A") == "A" or case_id in journey_cases)
}
analysis_cases = {case_id: case for case_id, case in practice_cases.items() if not case.get("hide_ai_first")}
normals = {k: c for k, c in practice_cases.items() if not c["labels"] and not c["pred"]}
journey_enabled = bool(journey_cases)
pre_items = [item for item in data.get("approved_quiz", ()) if item["quiz_kind"] == "사전"]
post_items = [item for item in data.get("approved_quiz", ()) if item["quiz_kind"] == "사후"]
course_responses = load_course_responses(records) if pre_items or post_items else {}
if not normals and not journey_enabled:
    st.error("정상 학습 사례가 없습니다.")
    st.stop()

# Streamlit은 버튼 클릭 시 코드를 다시 실행하므로 진행 상태를 보관합니다.
for key, value in {
    "learn": {}, "reports": {},
}.items():
    if key not in st.session_state:
        st.session_state[key] = value


def record_visit(case_id, *screens):
    if local_study:
        try:
            record_case_visit(local_study, case_id, *screens)
        except RecordsError:
            st.warning("학습 위치를 기록하지 못했습니다. 기록 DB 연결을 확인해 주세요.")


def db_course_ready():
    try:
        return all(local_study.has_judgment(case["id"]) for case in cases.values()
                   if case.get("hide_ai_first")
                   and (case["id"] in practice_cases or case["id"] in journey_cases))
    except RecordsError:
        st.warning("기록 DB에서 예비 판단 제출 여부를 확인하지 못했습니다.")
        return False


def show_db_materials():
    if not data["materials"]:
        st.caption("DB 교육 콘텐츠는 검토 통과 후 공개됩니다.")
        return
    if not db_course_ready():
        st.info("판단 연습을 제출하면 검토된 교육 자료가 열립니다. 전동기 자료에는 이 사례의 해설이 들어 있습니다.")
        return
    st.subheader("검토된 교육 자료")
    for item in data["materials"]:
        with st.expander(f"{item['content_id']} · {item['title']}"):
            st.caption(f"v{item['version']} · 팀 내부 교육 검토 통과 · 현장 승인 {item['site_approval']}")
            st.markdown(item["body_md"])
            if item["source_ref"]:
                st.caption(f"자료에 기록된 출처 · {item['source_ref']}")


def show_db_quiz(kind):
    items = [item for item in data["approved_quiz"] if item["quiz_kind"] == kind]
    if not items:
        return False
    with st.expander(f"{kind} 문항 · {len(items)}개", expanded=kind != "사전"):
        try:
            saved = local_study.quiz_answers()
        except RecordsError:
            st.error("기록 DB에서 제출된 답안을 읽지 못했습니다.")
            return False
        if all(item["quiz_id"] in saved for item in items):
            if kind == "사전":
                st.success(f"사전 응답 {len(items)}개를 저장했습니다.")
            else:
                score = sum(saved[item["quiz_id"]] for item in items)
                st.success(f"{kind} 문항 {len(items)}개 저장 완료 · {score}/{len(items)}개 정답")
                for item in items:
                    st.write(f"**{item['question']}**")
                    st.write(f"정답 · {item['options'][item['answer_index']]}")
                    st.caption(item["explanation"])
            return True
        if kind == "사전":
            st.caption("학습을 시작하기 전에 답해 보세요. 사전 응답은 평가 점수에 포함되지 않습니다.")
        with st.form(f"db_course_quiz_{kind}"):
            choices = []
            for index, item in enumerate(items, 1):
                if item["case_id"]:
                    st.caption(f"연결 사례 · {item['case_id']}")
                choices.append(st.radio(
                    f"{index}. {item['question']}", range(len(item["options"])), index=None,
                    format_func=item["options"].__getitem__, key=f"db_quiz_{item['quiz_id']}",
                ))
            submitted = st.form_submit_button(f"{kind} 문항 제출", type="primary")
        if submitted:
            if None in choices:
                st.warning("모든 문항에 답한 뒤 제출해 주세요.")
            else:
                try:
                    local_study.save_quiz(items, choices)
                except RecordsError:
                    st.error("답안을 기록 DB에 저장하지 못했습니다.")
                else:
                    if kind == "사후":
                        st.session_state.db_course_complete = True
                    st.rerun()
    return False

def fmt(variable, value):
    return f"{display_value(variable, value):,.2f}"

def show_coil(case):
    entry, exit_ = case["entry"], case["exit"]
    st.caption(f"사례 {case['id']} · 제품군 {case['prod']}")
    columns = st.columns(5)
    columns[0].metric("입측 두께", f"{entry['thickness']} mm")
    columns[1].metric("폭", f"{entry['width']:,} mm")
    columns[2].metric("입측 항복강도", f"{entry['ys']:g} MPa", help=PROCESS_TERMS["항복강도"])
    columns[3].metric("출측 두께", f"{exit_['thickness']} mm")
    columns[4].metric("출측 항복강도", f"{exit_['ys']:g} MPa", help=PROCESS_TERMS["항복강도"])
    if entry["thickness"] > 0:
        reduction = 100 * (entry["thickness"] - exit_["thickness"]) / entry["thickness"]
        st.caption(f"입측에서 출측까지 두께 감소율 {reduction:.1f}% · 입측·출측 두께로 계산")

def graph(case, variable, stand=None):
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
            suffix = f" {unit}" if unit != "단위 미기재" else ""
            pct = sample["pct"]
            deviation = f"정상 참고값 대비 {pct:+.1f}%" if pct else "표시 정밀도에서 편차 0.0%"
            st.write(
                f"Stand {stand}에서 **관측값 {fmt(variable, sample['val'])}{suffix}**, "
                f"**정상 참고값 {fmt(variable, sample['ref'])}{suffix}** · {deviation}"
            )
        with st.expander("쉬운 예시로 읽기"):
            st.write(example)

    st.altair_chart(deviation_chart(case, variable, stand), width="stretch")
    band = data["normal_p95"].get(variable)
    band_text = f" 회색 띠는 정상 코일 95%가 들어오는 편차 범위(±{band:.1f}%)입니다." if band else ""
    st.caption("막대는 각 스탠드에서 관측값이 제품군 정상 참고값보다 몇 % 크거나(위) 작은지(아래) 보여 줍니다."
               + band_text)
    suffix = f" ({unit})" if unit != "단위 미기재" else ""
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


def deviation_chart(case, variable, stand=None):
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
    band = data["normal_p95"].get(variable)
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
        row = {"변수": name, "단위": unit, "관측값": fmt(key, sample[key]["val"]),
               "제품군 참고값": fmt(key, sample[key]["ref"]),
               "참고값 대비": f"{sample[key]['pct']:+.1f}%"}
        if similar:
            row["유사 정상 관측값"] = fmt(key, similar["stands"][stand - 1][key])
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("제품군 참고값은 정상 대표값이고, 유사 정상 관측값은 예제에 연결된 정상 코일 한 건의 값입니다.")
    tension = case.get("tension")
    if tension and len(tension) == 6:
        st.markdown(f"**장력** · 입측 {tension[stand - 1]:,.0f} N · 출측 {tension[stand]:,.0f} N")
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


# 로그인 화면은 시연 계정을 사용하는 경우에만 표시합니다.
if require_login and st.session_state.get("role") != "trainee":
    st.title("ROLL WATCH")
    st.subheader("코일 한 건으로 배우는 냉간압연")
    st.info("합성 데이터 · 교육용 시연 · 실제 설비와 무관")
    with st.form("login"):
        username = st.text_input("아이디")
        password = st.text_input("비밀번호", type="password")
        submit = st.form_submit_button("로그인", type="primary")
    if submit:
        if username == "trainee" and password == "1234":
            st.session_state.role = username
            st.rerun()
        else:
            st.error("아이디 또는 비밀번호를 확인해 주세요.")
    st.caption("신입사원 시연 계정 · trainee / 1234")
    st.stop()

# 2. 메뉴 구성
st.sidebar.title("ROLL WATCH")
st.sidebar.caption("신입사원")
journey_page = "A~E 코일 학습"
pre_page = "사전 문항"
after_preview = pre_page if pre_items else "정상 공정 이해"
menus = [
    "냉간압연 미리보기",
    *([pre_page] if pre_items else []),
    "정상 공정 이해",
    "공정 용어 사전",
    *([journey_page] if journey_enabled else []),
    "이상 사례 분석",
    "대응 훈련",
    "학습 평가",
    "학습 결과",
]
preview_opened = st.session_state.get("overview_zoomed", False)

def unlocked_step():
    checks = st.session_state.get("dashboard_checkpoints", {})
    gates = [
        checks.get("preview"),
        *([course_quiz_complete(pre_items, course_responses) or checks.get("normal") or checks.get("glossary")]
          if pre_items else []),
        checks.get("normal") or not normals,
        checks.get("glossary"),
        st.session_state.get("analysis_evidence") or not analysis_cases,
        st.session_state.get("practice_judgments") or st.session_state.reports or not practice_cases,
        course_quiz_complete(post_items, course_responses) or st.session_state.get("db_course_complete") or any(
            "report" in attempt for attempt in st.session_state.get("learning_attempts", {}).values()
        ),
    ]
    if journey_enabled:
        gates.insert(menus.index(journey_page), checks.get("glossary"))
    return next((index for index, cleared in enumerate(gates) if not cleared), len(gates))


# 이전 화면에서 쓰던 번호가 붙은 메뉴 이름도 복원합니다.
saved_page = st.session_state.get("learn_page", menus[0])
if saved_page not in menus:
    saved_page = saved_page.partition(" ")[2]
last_unlocked = unlocked_step()
if saved_page in menus[:last_unlocked + 1]:
    st.session_state.learn_page = saved_page
else:
    st.session_state.learn_page = menus[last_unlocked]

# 메뉴 변경 함수
def change_page(menu):
    allowed = menu in menus[:unlocked_step() + 1]
    if allowed and (st.session_state.learn_page != menu or st.session_state.study_view_records):
        st.session_state.learn_page = menu
        st.session_state.study_view_records = False
        st.session_state.scroll_to_page_top = True


def next_lesson(label, *, check=None, ready=True):
    index = menus.index(label)
    unlocked = unlocked_step()
    title = f"다음 · {label}"
    checks = st.session_state.get("dashboard_checkpoints", {})
    if check and not checks.get(check) and index == unlocked + 1:
        if st.button(title, type="primary", disabled=not ready):
            def complete_checkpoint(explanation):
                st.session_state.setdefault("dashboard_checkpoints", {})[check] = True
                change_page(label)
                st.session_state.checkpoint_feedback = explanation

            checkpoint(check, complete_checkpoint)
        return
    st.button(
        title, type="primary", disabled=index > unlocked,
        on_click=change_page, args=(label,),
    )


# 메뉴 그룹의 이름은 테마에서 다른 사이드바 버튼과 구분하는 데 쓰입니다.
# 열린 마지막 메뉴가 지금 진행 중인 단계입니다.
st.sidebar.progress(
    (last_unlocked + 1) / len(menus),
    text=f"진행 {last_unlocked + 1}/{len(menus)}단계 · {menus[last_unlocked]}",
)
st.sidebar.caption("각 단계의 확인 활동을 마치면 다음 메뉴가 열립니다.")
# 메뉴는 순서대로 열리므로 잠긴 메뉴를 막는 단계는 마지막으로 열린 메뉴입니다.
blocking_menu = menus[last_unlocked] if last_unlocked < len(menus) else None
lock_hint = f"‘{blocking_menu}’의 확인 활동을 먼저 마쳐 주세요." if blocking_menu else None
with st.sidebar.container(key="learning_navigation", gap=None):
    for index, menu in enumerate(menus):
        locked = index > last_unlocked
        st.button(
            menu,
            key=f"menu_{menu}",
            width="stretch",
            type="primary" if st.session_state.learn_page == menu else "tertiary",
            disabled=locked,
            help=lock_hint if locked else None,
            on_click=change_page,
            args=(menu,),
        )

show_study_controls(records)
page = "학습 결과" if st.session_state.study_view_records else st.session_state.learn_page

if require_login:
    if st.sidebar.button("로그아웃", type="tertiary"):
        st.session_state.role = None
        st.rerun()
with st.sidebar:
    show_question_helper()
if st.session_state.pop("scroll_to_page_top", False):
    # 메뉴나 평가 단계가 연속해서 바뀌어도 각 전환에 한 번씩 실행합니다.
    scroll_request = st.session_state.get("scroll_request", 0) + 1
    st.session_state.scroll_request = scroll_request
    st.sidebar.html(
        f"""<script data-scroll-request="{scroll_request}">
        requestAnimationFrame(() => {{
            const main = document.querySelector('[data-testid="stMain"]');
            main?.scrollTo({{top: 0, behavior: 'instant'}});
            window.scrollTo({{top: 0, behavior: 'instant'}});
        }});
        </script>""",
        unsafe_allow_javascript=True,
    )
if sqlite_mode:
    st.caption("service.db · 합성 데이터 · 사후 분류 · 교육용")
else:
    st.caption(f"{source_label(data)} · 합성 사례 {len(cases)}건 · 사후 분류 · 교육용")
st.sidebar.caption(f"학습 기록 저장 · {records.backend_label}")
if any(case["candidate_status"] == "후보" for case in journey_cases.values()):
    st.sidebar.caption("시험 모드 · 후보 사례 포함")


def show_normal_checklist(progress):
    n_stands, n_vars = normal_progress(progress["stands"], progress["variables"])
    visited = set(progress["variables"])
    variables = []
    for key, (name, _) in VARIABLES.items():
        status = key in visited
        variables.append(
            f'<li data-checked="{str(status).lower()}" aria-label="{name} {"확인함" if status else "미확인"}">'
            f'<span aria-hidden="true">{"✓" if status else "○"}</span> {name}</li>'
        )
    summary = "기초 공정 탐색 완료" if n_stands == 5 and n_vars == 6 else "스탠드와 변수를 선택하면 자동으로 기록돼요."
    st.html(
        '<section class="normal-checklist" aria-labelledby="normal-checklist-title">'
        '<h2 id="normal-checklist-title">학습 체크리스트</h2>'
        '<div class="normal-checklist-progress">'
        f'<label>스탠드 확인 <strong>{n_stands}/5</strong><progress value="{n_stands}" max="5"></progress></label>'
        f'<label>정상 기준 비교 <strong>{n_vars}/6</strong><progress value="{n_vars}" max="6"></progress></label>'
        '</div><ul aria-label="정상 기준 비교 항목">' + "".join(variables) + '</ul>'
        f'<p>{summary}</p></section>'
    )


ASSESSMENT_STEP_KEY = "assessment_step"


def show_assessment_flow():
    """사후 문항 → 사례 문항 → 종합 평가를 한 흐름으로 보여 줍니다."""
    st.title("학습 평가")
    case_items = [item for item in data["approved_quiz"] if item["quiz_kind"] == "사례"]
    try:
        saved_answers = local_study.quiz_answers() if case_items else {}
    except RecordsError:
        saved_answers = {}
        st.warning("기록 DB에서 사례 문항 답안을 읽지 못했습니다.")
    attempts = st.session_state.get("learning_attempts", {})
    steps = {}
    if post_items:
        steps["사후 문항"] = course_quiz_complete(post_items, course_responses)
    if case_items:
        steps["사례 문항"] = all(item["quiz_id"] in saved_answers for item in case_items)
    steps["종합 평가 (A·B형)"] = any("report" in attempt for attempt in attempts.values())
    names = list(steps)

    # 처음 열면 아직 끝나지 않은 첫 단계를 보여 줍니다.
    if st.session_state.get(ASSESSMENT_STEP_KEY) not in names:
        st.session_state[ASSESSMENT_STEP_KEY] = next((name for name in names if not steps[name]), names[-1])
    done = sum(steps.values())
    st.progress(done / len(names), text=f"평가 {done}/{len(names)}단계 완료 · 순서대로 진행해 주세요")
    current = st.segmented_control(
        "평가 단계", names, key=ASSESSMENT_STEP_KEY, label_visibility="collapsed",
        format_func=lambda name: f"{names.index(name) + 1}. {name}{' ✓' if steps[name] else ''}",
    ) or names[0]

    if current == "사후 문항":
        show_course_quiz("사후", post_items, course_responses, records, pre_items=pre_items)
    elif current == "사례 문항":
        st.subheader("사례 문항")
        st.caption("대응 훈련에서 살펴본 사례와 검토된 교육 자료를 바탕으로 답합니다.")
        st.button("검토된 교육 자료 다시 보기", on_click=change_page, args=("대응 훈련",))
        if not db_course_ready():
            st.info("대응 훈련에서 예비 판단을 저장하면 사례 문항이 열립니다.")
        else:
            show_db_quiz("사례")
    else:
        show_assessment(cases, change_page, save_assessment=local_study.save_assessment, title=False)

    index = names.index(current)
    if steps[current] and index + 1 < len(names):
        def go_next():
            st.session_state[ASSESSMENT_STEP_KEY] = names[index + 1]
            st.session_state.scroll_to_page_top = True

        st.button(f"다음 평가 · {names[index + 1]}", type="primary", on_click=go_next)


def show_learning_page():
    if page == journey_page:
        case_journey.show_case_journey(data, local_study, service_path, cases=journey_cases,
                                      show_coil=show_coil, show_diagram=show_journey_diagram)
    elif page == pre_page:
        show_course_quiz("사전", pre_items, course_responses, records,
                         next_page="정상 공정 이해", on_next=change_page)
    elif page == "냉간압연 미리보기":
        st.title("냉간압연 미리보기")
        if journey_enabled:
            case_journey.show_preview_guide(after_preview)
        elif sqlite_mode:
            st.info("A~E 코일 학습은 확정 사례가 등록되면 열립니다.")
        if normals:
            process_lab.show_process_lab(next(iter(normals.values())))
        next_lesson(after_preview, check="preview", ready=preview_opened or not normals)

    # 3. 정상 공정 학습: 코일별로 5개 위치와 6개 변수를 기록
    elif page == "정상 공정 이해":
        st.title("정상 압연 공정부터 이해하기")
        st.write("냉간압연은 상온에 가까운 강판을 롤 사이로 통과시켜 **목표 두께까지 얇게 만드는** 공정입니다. 코일 한 건으로 다섯 압연기를 지나는 과정을 살펴보세요.")
        with st.container(key="normal_process_layout"):
            lesson, checklist = st.columns([3, 1.1], gap="medium") if normals else (st.container(), None)
            with lesson:
                show_learning_goals()
                show_basic_terms()
                if not normals:
                    st.info("지금은 정상 기준을 비교할 코일이 없습니다.")
                    next_lesson("공정 용어 사전")
                    return
                case_id = remembered_selectbox("정상 코일 선택", list(normals), key="normal_case")
                case = normals[case_id]
                record_visit(case_id, "A", "B")
                stage = show_normal_mill_viewer(case)

                st.subheader("선택한 코일의 수치 읽기")
                show_coil(case)
                progress = st.session_state.learn.setdefault(case_id, {"stands": [], "variables": []})
                stand = stage if 1 <= stage <= 5 else None
                if stand is not None:
                    if stand not in progress["stands"]:
                        progress["stands"].append(stand)
                    stand_table(case, stand)

                st.subheader("다섯 스탠드의 값 비교")
                variable = st.selectbox("살펴볼 공정 변수", list(VARIABLES), key=f"var_{case_id}",
                                        format_func=lambda x: VARIABLES[x][0])
                if variable not in progress["variables"]:
                    progress["variables"].append(variable)
                graph(case, variable, stand)
                next_lesson("공정 용어 사전", check="normal")
            with checklist.container(key="normal_process_checklist"):
                show_normal_checklist(progress)

    # 4. 공정 용어 사전
    elif page == "공정 용어 사전":
        st.title("공정 용어 사전")
        st.write("용어를 검색하거나, 그림에서 소재와 설비가 어떻게 움직이는지 비교해 보세요.")
        show_glossary()
        next_lesson(journey_page if journey_enabled else "이상 사례 분석", check="glossary")

    # 5. 사례 분석
    elif page == "이상 사례 분석":
        st.title("이상 사례 분석")
        st.write("예시에서 숫자 읽는 법을 본 뒤, 새 코일에서 같은 방법으로 두 값을 비교해 보세요.")
        show_analysis_example()
        st.subheader("새 코일에서 두 값 비교하기")
        if not analysis_cases:
            st.info("정상 기준과 비교할 분석 사례가 없습니다.")
            next_lesson("대응 훈련")
            return
        with st.expander("제품군으로 사례 좁히기"):
            products = sorted({item["prod"] for item in analysis_cases.values()})
            product = remembered_selectbox("제품군 필터", ["전체", *products], key="analysis_product")
        options = [key for key, item in analysis_cases.items() if product == "전체" or item["prod"] == product]
        case = analysis_cases[remembered_selectbox("코일 사례", options, key="analysis_id")]
        record_visit(case["id"], "A", "B")
        focus_stand, focus_var, deviation = focus_observation(case, data["normal_p95"])
        show_mill_viewer(case, focus_stand, focus_var)
        show_analysis_question(case, focus_stand, focus_var, show_coil=show_coil)
        evidence = st.session_state.analysis_evidence.get(case["id"])
        if evidence is not None:
            record_visit(case["id"], "C")
            stand, observed_var, memo, follow_up = evidence
            st.caption(f"저장한 위치 · S{stand} · {VARIABLES[observed_var][0]}")
            st.markdown("**비교한 사실**")
            st.text(memo)
            st.markdown("**추가 확인 항목**")
            st.text(follow_up)
            st.subheader("AI 분류와 원본 라벨 비교")
            prediction, label = st.columns(2)
            with prediction:
                threshold = case.get("threshold", data["threshold"])
                precision = 3 if case.get("eval_scheme") == "B" else 4
                # 원본 임계값은 화면에 한 번만 보이도록 도움말로 옮깁니다.
                st.metric("AI 이상 점수", f"{case['p']:.3f}",
                          help=f"저장된 예측의 판정 임계값은 {threshold:.6f}입니다.")
                scheme = f" · 평가 {case['eval_scheme']}" if sqlite_mode else ""
                st.caption(f"{'이상 경보' if case['pred'] else '정상 분류'} · 판정 임계값 {threshold:.{precision}f}{scheme}")
            with label:
                st.metric("분류 결과 비교", CLASS_NAMES[case["kind"]])
                st.write(f"합성 데이터 원본 라벨 · {label_names(case['labels'])}")
            st.info(f"이 사례에서 먼저 살펴본 S{focus_stand} {VARIABLES[focus_var][0]}의 참고값 대비 편차는 {deviation:+.1f}%입니다. 원인을 판단하려면 관련 변수와 정상 비교 자료를 함께 확인합니다.")
            st.caption("AI 점수는 **사전에 계산한 값**입니다.")
        with st.expander("코일 정보, 다른 스탠드 수치와 그래프 보기"):
            show_coil(case)
            st.caption(f"유사 정상 코일 · {case['normal']['id']}" if case.get("normal") else "유사 정상 코일 미제공")
            selected_stand = st.radio("스탠드", range(1, 6), index=focus_stand - 1, horizontal=True,
                                      format_func=lambda x: f"Stand {x}", key=f"analysis_stand_{case['id']}")
            variable = st.selectbox("비교 변수", list(VARIABLES), index=list(VARIABLES).index(focus_var),
                                    format_func=lambda x: VARIABLES[x][0], key=f"analysis_var_{case['id']}")
            stand_table(case, selected_stand)
            graph(case, variable, selected_stand)
        next_lesson("대응 훈련")

    # 6. 팝업 대응 훈련
    @st.dialog("신입사원 대응 가이드", width="large")
    def training_dialog(case_id):
        case = cases[case_id]
        focus_stand, focus_var, deviation = focus_observation(case, data["normal_p95"])
        show_observation_numbers(case, focus_stand, focus_var)
        st.caption(VARIABLE_GUIDE[focus_var][0])
        st.info(f"제품군 정상 참고값 대비 {deviation:+.1f}% (고장 원인 확정 아님)")
        st.markdown("**01. 소재 조건과 관측 위치 파악**")
        st.write(f"입측 {case['entry']['thickness']} mm · 출측 {case['exit']['thickness']} mm")
        st.markdown("**02. 정상 참고값과 비교**")
        st.write("다른 공정 변수도 확인해 관측 근거를 모아 보세요.")
        with st.form(f"training_form_{case_id}"):
            check1 = st.checkbox("소재 조건과 스탠드를 확인했습니다.")
            check2 = st.checkbox("관측값과 정상 참고값을 비교했습니다.")
            check3 = st.checkbox("관련 변수도 확인하고 원인을 단정하지 않았습니다.")
            st.markdown("**03. 판단 및 보고 연습**")
            judgment = st.selectbox("추가 확인 요청", ["이상 의심 · 담당자 확인 필요", "운전 조건 재확인 필요", "판단 보류"])
            memo = st.text_area("관측 근거 및 요청 내용", placeholder="S__에서 __을 확인했습니다. 관측 __, 정상 참고 __입니다. 담당자에게 __ 확인을 요청합니다.")
            submit = st.form_submit_button("교육용 기록 저장", type="primary")
        if submit:
            if not (check1 and check2 and check3 and memo.strip()):
                st.error("세 가지 확인 항목과 보고 근거를 모두 작성해 주세요.")
            else:
                st.session_state.reports[case_id] = {
                    "judgment": judgment, "memo": memo.strip(), "reviewed": False, "submission_id": uuid4().hex,
                }
                if save_progress(records):
                    st.rerun()
        st.caption("실제 담당자에게 전송되지 않습니다. 임의 조작이나 재가동 판단은 하지 않습니다.")

    if page == "대응 훈련":
        st.title("신입사원 대응 훈련")
        show_judgment_practice(
            practice_cases, picks=data.get("guided_cases"),
            save_judgment=local_study.save_judgment if local_study else None,
        )
        if local_study:
            show_db_materials()
        next_lesson("학습 평가")
        if not analysis_cases:
            return
        with st.expander("다른 코일로 관측 보고 연습"):
            case_id = remembered_selectbox("훈련할 코일", list(analysis_cases), key="training_id")
            if st.button("단계별 대응 가이드 열기"):
                training_dialog(case_id)
            if case_id in st.session_state.reports:
                report = st.session_state.reports[case_id]
                st.success("교육용 인계 기록이 작성되었습니다.")
                st.write("AI 예측:", "이상" if cases[case_id]["pred"] else "정상")
                st.write("원본 정답:", label_names(cases[case_id]["labels"]))
                st.write("작성한 판단:", report["judgment"])
                st.text(report["memo"])
                st.download_button("인계 기록 다운로드", f"{case_id}\n{report['judgment']}\n{report['memo']}",
                                   file_name="training_report.txt")

    elif page == "학습 평가":
        refresh_assessments(records)
        if local_study and data["approved_quiz"]:
            show_assessment_flow()
        else:
            show_assessment(cases, change_page, save_assessment=records.save_assessment)
        next_lesson("학습 결과")

    elif page == "학습 결과":
        st.title("학습 결과")
        refresh_assessments(records)
        if st.session_state.study_view_records:
            st.caption(f"이어서 학습할 화면 · {st.session_state.learn_page}")
            continue_from_records(records)
        completed = sum(normal_progress(p["stands"], p["variables"]) == (5, 6)
                        for p in st.session_state.learn.values())
        columns = st.columns(3)
        columns[0].metric("정상 공정 탐색 완료", f"{completed}건")
        columns[1].metric("교육용 인계 기록", f"{len(st.session_state.reports)}건")
        reports = st.session_state.reports
        try:
            reviews = records.report_reviews() if reports else {}
        except RecordsError:
            reviews = None
            st.warning("인계 보고의 교육 담당자 피드백을 불러오지 못했습니다.")
        feedback = {case_id: (reviews or {}).get((case_id, report_submission_id(report)))
                    for case_id, report in reports.items()}
        reviewed = {case_id for case_id, report in reports.items()
                    if report.get("reviewed") or feedback[case_id] is not None}
        columns[2].metric("교육 역할 검토", "—" if reviews is None else f"{len(reviewed)}건")
        for case_id, report in reports.items():
            status = "검토 완료" if case_id in reviewed else "작성 완료"
            with st.expander(f"{case_id} · {status}"):
                st.write(report["judgment"])
                st.text(report["memo"])
                if feedback[case_id] is not None:
                    st.markdown("**교육 담당자 피드백**")
                    st.text(feedback[case_id])
        show_assessment_results()
        if local_study:
            try:
                judgments, assessments = local_study.saved_counts()
                quiz_answers = local_study.quiz_answers()
                history = local_study.journey_history()
            except RecordsError:
                st.warning("기록 DB에서 저장 건수를 읽지 못했습니다.")
            else:
                st.info(f"이 학습 세션의 저장 기록 · 예비 판단 {judgments}건 · ROLL WATCH 평가 {assessments}건")
                if history:
                    rows = {}
                    for case_id, stage in history:
                        rows.setdefault(case_id, []).append(stage)
                    st.dataframe(
                        [{"코일": case_id, "기록된 단계": " · ".join(stages)} for case_id, stages in rows.items()],
                        hide_index=True,
                    )
                if data["approved_quiz"]:
                    for kind in ("사전", "사례", "사후"):
                        IDs = [item["quiz_id"] for item in data["approved_quiz"] if item["quiz_kind"] == kind]
                        submitted = [quiz_answers[quiz_id] for quiz_id in IDs if quiz_id in quiz_answers]
                        result = f"{kind} 답안 {len(submitted)}/{len(IDs)}개 저장"
                        if kind != "사전" and submitted:
                            result += f" · {sum(submitted)}/{len(submitted)}개 정답"
                        st.write(result)
        st.caption("학습 코드로 다시 들어오면 내 기록을 확인할 수 있습니다.")


try:
    if feedback := st.session_state.pop("checkpoint_feedback", None):
        st.success(f"정답이에요. {feedback}")
    show_learning_page()
finally:
    if not st.session_state.study_view_records:
        save_progress(records)


st.divider()
st.caption(
    "출처: [철강 제조 흐름 (포스코 뉴스룸)](https://newsroom.posco.com/en/factories-produce-steel-smart-way/) · "
    "[산세 설비 (Primetals Technologies)](https://www.primetals.com/en/portfolio/solutions/processing/pickling-lines/) · "
    "[연속식 냉간압연 (Primetals Technologies)](https://www.primetals.com/en/portfolio/solutions/cold-rolling/tandem-cold-mill/) · "
    "[TCM 합성 데이터 및 변수 정의 (Zenodo, CC BY 4.0)](https://zenodo.org/records/11469702)"
)
