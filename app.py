"""ROLL WATCH 냉간압연 공정 학습 앱."""
from os import getenv
from pathlib import Path

import pandas as pd
import streamlit as st
from data_utils import (
    load_cases, display_value, normal_progress, label_names, focus_observation,
    VARIABLES, CLASS_NAMES,
)
from glossary import PROCESS_STAGES, PROCESS_TERMS, VARIABLE_GUIDE
from learning import (
    RESERVED_CASE_IDS, show_assessment, show_assessment_results, show_judgment_practice, show_learning_goals,
)
from mill_diagram import mill_diagram
from process_lab import show_process_lab
from study_tools import checkpoint, show_glossary, show_question_helper

st.set_page_config(page_title="ROLL WATCH | 냉간압연 공정 학습", layout="wide", page_icon="🏭")
st.html(Path(__file__).with_name("theme.css"))
require_login = getenv("ROLL_WATCH_REQUIRE_LOGIN") == "1"
try:
    data = load_cases()
except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
    st.error(f"데이터 파일을 확인하세요: {exc}")
    st.stop()

cases = {case["id"]: case for case in data["cases"]}
practice_cases = {case_id: case for case_id, case in cases.items() if case_id not in RESERVED_CASE_IDS}
normals = {k: c for k, c in practice_cases.items() if not c["labels"] and not c["pred"]}
if not normals:
    st.error("정상 학습 사례가 없습니다.")
    st.stop()

# Streamlit은 버튼 클릭 시 코드를 다시 실행하므로 진행 상태를 보관합니다.
for key, value in {
    "role": None, "learn": {}, "reports": {},
}.items():
    if key not in st.session_state:
        st.session_state[key] = value
if not require_login and st.session_state.role is None:
    st.session_state.role = "trainee"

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
    definition, reading, example = VARIABLE_GUIDE[variable]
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
                f"Stand {stand}에서 관측값 {fmt(variable, sample['val'])}{suffix}, "
                f"정상 참고값 {fmt(variable, sample['ref'])}{suffix} · {deviation}"
            )
        with st.expander("쉬운 예시로 읽기"):
            st.write(example)

    # X축은 시간축이 아닌 스탠드 위치입니다.
    reference = "제품군 정상 참고값"
    values = pd.DataFrame({
        "스탠드": [f"S{i}" for i in range(1, 6)],
        "관측값": [display_value(variable, s[variable]["val"]) for s in case["stands"]],
        reference: [display_value(variable, s[variable]["ref"]) for s in case["stands"]],
    })
    st.bar_chart(
        values, x="스탠드", y=["관측값", reference], stack=False,
        x_label="스탠드 위치", y_label=f"{name} ({unit})", color=["#2466a6", "#73879a"],
    )
    st.caption("가로축은 스탠드 위치입니다. 각 위치에서 관측값과 같은 제품군의 정상 참고값을 비교해 보세요.")
    with st.expander("그래프 수치 표 보기"):
        st.dataframe(values, hide_index=True, width="stretch")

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


def select_process_stage(stage_key, stage):
    st.session_state[stage_key] = stage


def walk_through_process(case):
    st.subheader("그림으로 따라가는 냉간압연")
    stage_key = f"stage_{case['id']}"
    diagram_key = f"mill_{case['id']}"
    last_stage = len(PROCESS_STAGES) - 1
    stage = st.session_state.get(stage_key, 0)

    def on_diagram_stage_change():
        clicked = st.session_state[diagram_key].stage
        if type(clicked) is int and 0 <= clicked <= last_stage:
            select_process_stage(stage_key, clicked)

    st.caption("그림에서 위치 이름이나 설비를 눌러 보세요.")
    mill_diagram(
        data={
            "stage": stage,
            "entry": f"{case['entry']['thickness']:g} mm",
            "exit": f"{case['exit']['thickness']:g} mm",
        },
        key=diagram_key,
        on_stage_change=on_diagram_stage_change,
    )
    st.caption("그림의 두께 변화는 원리를 보여주는 모식도입니다. 양쪽의 두께 수치는 선택한 합성 사례에서 가져왔습니다.")
    with st.container(horizontal=True):
        st.button(
            "← 이전 위치", key="previous_process_stage", disabled=stage == 0,
            on_click=select_process_stage, args=(stage_key, stage - 1),
        )
        st.button(
            "다음 위치 →", key="next_process_stage", disabled=stage == last_stage, type="primary",
            on_click=select_process_stage, args=(stage_key, stage + 1),
        )

    label, description, prompt = PROCESS_STAGES[stage]
    with st.container(border=True):
        st.markdown(f"**{label}**")
        st.write(description)
        st.write(prompt)
    return stage


# 로그인 화면은 시연 계정을 사용하는 경우에만 표시합니다.
if require_login and st.session_state.role is None:
    st.title("ROLL WATCH")
    st.subheader("코일 한 건으로 배우는 냉간압연")
    st.info("합성 데이터 · 교육용 시연 · 실제 설비와 무관")
    with st.form("login"):
        username = st.text_input("아이디")
        password = st.text_input("비밀번호", type="password")
        submit = st.form_submit_button("로그인", type="primary")
    if submit:
        if username in ("trainee", "trainer") and password == "1234":
            st.session_state.role = username
            st.rerun()
        else:
            st.error("아이디 또는 비밀번호를 확인해 주세요.")
    st.caption("신입사원 trainee / 1234 · 교육 담당자 trainer / 1234")
    st.stop()

# 2. 메뉴 구성
st.sidebar.title("ROLL WATCH")
st.sidebar.caption("신입사원" if st.session_state.role == "trainee" else "교육 담당자")
menus = [
    "냉간압연 미리보기",
    "정상 공정 이해",
    "공정 용어 사전",
    "이상 사례 분석",
    "대응 훈련",
    "학습 평가",
    "학습 결과",
]

def unlocked_step():
    checks = st.session_state.get("dashboard_checkpoints", {})
    gates = (
        checks.get("preview"),
        checks.get("normal"),
        checks.get("glossary"),
        st.session_state.get("analysis_evidence"),
        st.session_state.get("practice_judgments") or st.session_state.reports,
        any("report" in attempt for attempt in st.session_state.get("learning_attempts", {}).values()),
    )
    return next((index for index, cleared in enumerate(gates) if not cleared), len(gates))


# 이전 화면에서 쓰던 번호가 붙은 메뉴 이름도 복원합니다.
saved_page = st.session_state.get("learn_page", menus[0])
if saved_page not in menus:
    saved_page = saved_page.partition(" ")[2]
last_unlocked = unlocked_step()
st.session_state.learn_page = saved_page if saved_page in menus[:last_unlocked + 1] else menus[last_unlocked]

# 메뉴 변경 함수
def change_page(menu):
    if menu in menus[:unlocked_step() + 1] and st.session_state.learn_page != menu:
        st.session_state.learn_page = menu
        st.session_state.scroll_to_page_top = True


def next_lesson(label):
    index = menus.index(label)
    st.button(
        f"다음 · {label}", type="primary", disabled=index > unlocked_step(),
        on_click=change_page, args=(label,),
    )


# 메뉴 그룹의 이름은 테마에서 다른 사이드바 버튼과 구분하는 데 쓰입니다.
st.sidebar.caption("각 단계의 확인 활동을 마치면 다음 메뉴가 열립니다.")
with st.sidebar.container(key="learning_navigation", gap=None):
    for i, menu in enumerate(menus):
        st.button(
            menu,
            key=f"menu_{i}",
            width="stretch",
            type="primary" if st.session_state.learn_page == menu else "tertiary",
            disabled=i > last_unlocked,
            help="앞 단계의 확인 활동을 먼저 마쳐 주세요." if i > last_unlocked else None,
            on_click=change_page,
            args=(menu,),
        )

page = st.session_state.learn_page

if require_login:
    if st.sidebar.button("로그아웃", type="tertiary"):
        st.session_state.role = None
        st.rerun()
else:
    next_role = "trainer" if st.session_state.role == "trainee" else "trainee"
    role_button = "교육 담당자 모드" if next_role == "trainer" else "학습자 모드"
    if st.sidebar.button(role_button, key="demo_role_switch", type="tertiary"):
        st.session_state.role = next_role
        st.session_state.scroll_to_page_top = True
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
st.caption(f"TCM Dataset 3 · 합성 사례 {len(cases)}건 · 사후 분류 · 교육용")

if page == "냉간압연 미리보기":
    st.title("냉간압연 미리보기")
    show_process_lab(next(iter(normals.values())))
    if st.session_state.get("overview_zoomed"):
        checkpoint(
            "preview", "산세와 냉간압연은 각각 어떤 일을 하나요?",
            ("산세에서 표면 산화물을 제거하고, 냉간압연에서 두께를 줄입니다.",
             "산세에서 두께를 줄이고, 냉간압연에서 강판을 굳힙니다.",
             "두 단계 모두 강판의 폭을 측정합니다."),
            "산세에서 표면 산화물을 제거하고, 냉간압연에서 두께를 줄입니다.",
            "산세는 표면을 준비하고, 작업 롤은 강판을 눌러 두께를 줄입니다.",
        )
    next_lesson("정상 공정 이해")

# 3. 정상 공정 학습: 코일별로 5개 위치와 6개 변수를 기록
elif page == "정상 공정 이해":
    st.title("정상 압연 공정부터 이해하기")
    st.write("냉간압연은 상온에 가까운 강판을 롤 사이로 통과시켜 목표 두께까지 얇게 만드는 공정입니다. 코일 한 건으로 다섯 압연기를 지나는 과정을 살펴보세요.")
    show_learning_goals()
    with st.expander("처음 보는 분을 위한 기본 용어"):
        for term in ("코일과 스트립", "입측과 출측", "스탠드와 작업 롤"):
            st.markdown(f"**{term}**")
            st.write(PROCESS_TERMS[term])
    case_id = st.selectbox("정상 코일 선택", list(normals))
    case = normals[case_id]
    stage = walk_through_process(case)

    st.subheader("선택한 코일의 수치 읽기")
    show_coil(case)
    left, right = st.columns([3, 1])
    progress = st.session_state.learn.setdefault(case_id, {"stands": [], "variables": []})
    with left:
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
    with right:
        st.subheader("학습 체크리스트")
        n_stands, n_vars = normal_progress(progress["stands"], progress["variables"])
        st.write(f"{'✅' if n_stands == 5 else '◻️'} 스탠드 확인 {n_stands}/5")
        st.progress(n_stands / 5)
        st.write(f"{'✅' if n_vars == 6 else '◻️'} 정상 기준 비교 {n_vars}/6")
        st.progress(n_vars / 6)
        for key, (name, _) in VARIABLES.items():
            st.caption(("✓ " if key in progress["variables"] else "○ ") + name)
        if n_stands == 5 and n_vars == 6:
            st.success("기초 공정 탐색 완료! 다음 단계로 이동해 보세요.")
        else:
            st.info("변수와 스탠드를 모두 선택하면 자동으로 체크됩니다.")
        st.caption("선택 기록을 나타내며 이해도 자체를 검증하는 것은 아닙니다.")
    checkpoint(
        "normal", "S3 출측 장력과 같은 강판 구간을 가리키는 값은 무엇인가요?",
        ("S3 입측 장력", "S4 입측 장력", "S5 출측 장력"), "S4 입측 장력",
        "S3을 나와 S4에 들어가기 전까지는 같은 강판 구간입니다.",
    )
    next_lesson("공정 용어 사전")

# 4. 공정 용어 사전
elif page == "공정 용어 사전":
    st.title("공정 용어 사전")
    st.write("용어를 검색하거나, 그림에서 소재와 설비가 어떻게 움직이는지 비교해 보세요.")
    show_glossary()
    checkpoint(
        "glossary", "입측 2.00 mm, 출측 1.50 mm인 스탠드의 압하율은 얼마인가요?",
        ("0.5%", "25%", "75%"), "25%",
        "줄어든 두께 0.50 mm를 그 스탠드의 입측 두께 2.00 mm로 나누면 25%입니다.",
    )
    next_lesson("이상 사례 분석")

# 5. 사례 분석
elif page == "이상 사례 분석":
    st.title("이상 사례 분석")
    st.write("공정 수치를 먼저 읽고 근거를 작성한 뒤, AI 분류와 원본 라벨을 비교해 보세요.")
    products = sorted({case["prod"] for case in practice_cases.values()})
    product = st.selectbox("제품군 필터", ["전체", *products])
    options = [key for key, item in practice_cases.items() if product == "전체" or item["prod"] == product]
    first_case = next((key for key in options if practice_cases[key]["kind"] == "TP"), options[0])
    case = cases[st.selectbox("코일 사례", options, index=options.index(first_case), key="analysis_id")]
    show_coil(case)
    st.subheader("관측값과 정상 참고값 비교")
    st.caption(f"유사 정상 코일: {case['normal']['id']}" if case.get("normal") else "유사 정상 코일 미제공")
    selected_stand = st.radio("스탠드", range(1, 6), horizontal=True,
                              format_func=lambda x: f"Stand {x}", key=f"analysis_stand_{case['id']}")
    stand_table(case, selected_stand)
    variable = st.selectbox("비교 변수", list(VARIABLES), format_func=lambda x: VARIABLES[x][0], key="analysis_var")
    graph(case, variable, selected_stand)
    st.subheader("관측 근거 작성")
    evidence_by_case = st.session_state.setdefault("analysis_evidence", {})
    evidence = evidence_by_case.get(case["id"])
    if evidence is None:
        st.caption(f"현재 비교 중인 값은 S{selected_stand}의 {VARIABLES[variable][0]}입니다. 다른 위치나 변수로 바꿀 수 있습니다.")
        with st.form(f"case_evidence_{case['id']}"):
            memo = st.text_area(
                "어떤 수치가 정상 참고값과 어떻게 달랐나요?",
                placeholder="스탠드와 변수 / 관측값과 참고값 / 어느 쪽이 얼마나 큰지", max_chars=600,
            )
            follow_up = st.text_area(
                "판단하기 전에 무엇을 더 확인하겠어요?",
                placeholder="같은 스탠드의 다른 변수나 유사 정상 코일 등", max_chars=500,
            )
            submit = st.form_submit_button("근거 저장하고 분류 결과 보기", type="primary")
        if submit:
            if memo.strip() and follow_up.strip():
                evidence_by_case[case["id"]] = (selected_stand, variable, memo.strip(), follow_up.strip())
                st.rerun()
            st.warning("관측값을 비교한 근거와 추가 확인 항목을 모두 적어 주세요.")
    else:
        stand, observed_var, memo, follow_up = evidence
        st.caption(f"저장한 위치 · S{stand} · {VARIABLES[observed_var][0]}")
        st.text(memo)
        st.markdown("**추가 확인 항목**")
        st.text(follow_up)
        st.subheader("AI 분류와 원본 라벨 비교")
        prediction, label = st.columns(2)
        with prediction:
            st.metric("AI 이상 점수", f"{case['p']:.3f}")
            st.caption(f"{'이상 경보' if case['pred'] else '정상 분류'} · 예제 분류 기준 {data['threshold']:.3f}")
        with label:
            st.metric("분류 결과 비교", CLASS_NAMES[case["kind"]])
            st.write(f"합성 데이터 원본 라벨 · {label_names(case['labels'])}")
        focus_stand, focus_var, deviation = focus_observation(case, data["normal_p95"])
        st.info(
            f"비교 예시 · S{focus_stand}의 {VARIABLES[focus_var][0]}은 제품군 정상 참고값 대비 {deviation:+.1f}%입니다. "
            "다른 변수의 관측값도 함께 보고, 원인 판단에는 추가 자료가 필요하다는 점을 확인하세요."
        )
        st.caption("예제의 AI 점수는 사전에 계산한 값입니다.")
    next_lesson("대응 훈련")

# 6. 팝업 대응 훈련
@st.dialog("신입사원 대응 가이드", width="large")
def training_dialog(case_id):
    case = cases[case_id]
    focus_stand, focus_var, deviation = focus_observation(case, data["normal_p95"])
    st.write(f"사례 {case_id} · Stand {focus_stand} · {VARIABLES[focus_var][0]}")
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
        memo = st.text_area("관측 근거 및 요청 내용", placeholder="어떤 위치에서 어떤 변수가 얼마나 달랐는지 기록해 보세요.")
        submit = st.form_submit_button("교육용 기록 저장", type="primary")
    if submit:
        if not (check1 and check2 and check3 and memo.strip()):
            st.error("세 가지 확인 항목과 보고 근거를 모두 작성해 주세요.")
        else:
            st.session_state.reports[case_id] = {"judgment": judgment, "memo": memo.strip(), "reviewed": False}
            st.rerun()
    st.caption("실제 담당자에게 전송되지 않습니다. 임의 조작이나 재가동 판단은 하지 않습니다.")

if page == "대응 훈련":
    st.title("신입사원 대응 훈련")
    if st.session_state.role == "trainee":
        show_judgment_practice(practice_cases)
        next_lesson("학습 평가")
        with st.expander("다른 코일로 관측 보고 연습"):
            case_id = st.selectbox("훈련할 코일", list(practice_cases), key="training_id")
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
    else:
        st.info("교육 담당자용 채점은 학습 평가에서, 인계 기록 검토는 학습 결과에서 진행할 수 있습니다.")

elif page == "학습 평가":
    show_assessment(cases, change_page, require_login=require_login)
    next_lesson("학습 결과")

elif page == "학습 결과":
    st.title("학습 결과")
    completed = sum(normal_progress(p["stands"], p["variables"]) == (5, 6)
                    for p in st.session_state.learn.values())
    columns = st.columns(3)
    columns[0].metric("정상 공정 탐색 완료", f"{completed}건")
    columns[1].metric("교육용 인계 기록", f"{len(st.session_state.reports)}건")
    columns[2].metric("교육 역할 검토", f"{sum(r['reviewed'] for r in st.session_state.reports.values())}건")
    for case_id, report in st.session_state.reports.items():
        with st.expander(f"{case_id} · {'검토 완료' if report['reviewed'] else '작성 완료'}"):
            st.write(report["judgment"])
            st.text(report["memo"])
            if st.session_state.role == "trainer" and not report["reviewed"]:
                if st.button("교육 역할 검토 완료", key=f"review_{case_id}"):
                    report["reviewed"] = True
                    st.rerun()
    show_assessment_results()
    st.caption("세션 기반 임시 기록입니다. 새로고침/서버 재시작 시 초기화될 수 있습니다. 실제 인증·DB 저장·기업 승인 아님.")

st.divider()
st.caption(
    "출처: [철강 제조 흐름 (포스코 뉴스룸)](https://newsroom.posco.com/en/factories-produce-steel-smart-way/) · "
    "[산세 설비 (Primetals Technologies)](https://www.primetals.com/en/portfolio/solutions/processing/pickling-lines/) · "
    "[연속식 냉간압연 (Primetals Technologies)](https://www.primetals.com/en/portfolio/solutions/cold-rolling/tandem-cold-mill/) · "
    "[TCM 합성 데이터 및 변수 정의 (Zenodo, CC BY 4.0)](https://zenodo.org/records/11469702)"
)
