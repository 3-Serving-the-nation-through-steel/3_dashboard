"""학습 메뉴, 메뉴 잠금 조건과 화면 사이에서 함께 쓰는 학습 데이터."""
from dataclasses import dataclass, field

import streamlit as st

from course_quiz import complete as course_quiz_complete
from learning import RESERVED_CASE_IDS
from records_db import RecordsError
from study_session import record_case_visit
from study_tools import checkpoint
from app_logging import get_logger

logger = get_logger("course")

# 메뉴 이름은 학습 기록(learn_page)에 저장되므로 바꾸면 이어하기 위치가 첫 화면으로 돌아갑니다.
MENU_PREVIEW = "냉간압연 미리보기"
MENU_PRE_QUIZ = "사전 문항"
MENU_NORMAL = "정상 공정 이해"
MENU_GLOSSARY = "공정 용어 사전"
MENU_JOURNEY = "A~E 코일 학습"
MENU_ANALYSIS = "이상 사례 분석"
MENU_TRAINING = "대응 훈련"
MENU_ASSESSMENT = "학습 평가"
MENU_RESULTS = "학습 결과"


def build_menus(has_pre_quiz, has_journey):
    return [
        MENU_PREVIEW,
        *([MENU_PRE_QUIZ] if has_pre_quiz else []),
        MENU_NORMAL,
        MENU_GLOSSARY,
        *([MENU_JOURNEY] if has_journey else []),
        MENU_ANALYSIS,
        MENU_TRAINING,
        MENU_ASSESSMENT,
        MENU_RESULTS,
    ]


def first_locked(menus, gates):
    """메뉴는 순서대로 열립니다. 완료 조건을 처음 통과하지 못한 메뉴까지 열려 있습니다."""
    return next((index for index, menu in enumerate(menus[:-1]) if not gates[menu]), len(menus) - 1)


@dataclass
class Course:
    data: dict
    records: object
    local_study: object
    sqlite_mode: bool
    service_path: object
    cases: dict = field(init=False)
    journey_cases: dict = field(init=False)
    practice_cases: dict = field(init=False)
    analysis_cases: dict = field(init=False)
    normals: dict = field(init=False)
    pre_items: list = field(init=False)
    post_items: list = field(init=False)
    menus: list = field(init=False)

    def __post_init__(self):
        data = self.data
        self.cases = {case["id"]: case for case in data["cases"]}
        self.journey_cases = {case_id: self.cases[case_id] for case_id in data.get("journey_case_ids", ())}
        # 스탠드별 연습에는 전체 참고값이 필요합니다. A~E는 관측값만 있는 사례도 씁니다.
        self.practice_cases = {
            case_id: case for case_id, case in self.cases.items()
            if case_id not in RESERVED_CASE_IDS and case.get("module_id", 0) in (0, 1)
            and case.get("has_full_baseline", True)
            and (case.get("eval_scheme", "A") == "A" or case_id in self.journey_cases)
        }
        # 이상 사례 분석 화면이 정상 코일로 시작하지 않도록 실제 이상(원본 라벨 있음) 사례를 앞에 둡니다.
        # 정상·오탐 사례도 비교용으로 남겨 두되 뒤로 보냅니다. sorted는 같은 그룹 안의 순서를 그대로 지킵니다.
        self.analysis_cases = dict(sorted(
            ((case_id, case) for case_id, case in self.practice_cases.items() if not case.get("hide_ai_first")),
            key=lambda item: not item[1]["labels"],
        ))
        self.normals = {k: c for k, c in self.practice_cases.items() if not c["labels"] and not c["pred"]}
        self.pre_items = [item for item in data.get("approved_quiz", ()) if item["quiz_kind"] == "사전"]
        self.post_items = [item for item in data.get("approved_quiz", ()) if item["quiz_kind"] == "사후"]
        self.case_items = [item for item in data.get("approved_quiz", ()) if item["quiz_kind"] == "사례"]
        self.menus = build_menus(bool(self.pre_items), self.journey_enabled)
        self.course_responses = {}

    @property
    def journey_enabled(self):
        return bool(self.journey_cases)

    @property
    def after_preview(self):
        return MENU_PRE_QUIZ if self.pre_items else MENU_NORMAL

    # ── 메뉴 잠금 ──
    def gates(self):
        """메뉴별 완료 조건. 마지막 메뉴(학습 결과)는 조건이 없습니다."""
        state = st.session_state
        checks = state.get("dashboard_checkpoints", {})
        attempts = state.get("learning_attempts", {}).values()
        return {
            MENU_PREVIEW: checks.get("preview"),
            MENU_PRE_QUIZ: (course_quiz_complete(self.pre_items, self.course_responses)
                            or checks.get("normal") or checks.get("glossary")),
            MENU_NORMAL: checks.get("normal") or not self.normals,
            MENU_GLOSSARY: checks.get("glossary"),
            # A~E 코일 학습은 선택 과정이라 용어 사전을 마치면 다음 메뉴도 함께 열립니다.
            MENU_JOURNEY: checks.get("glossary"),
            MENU_ANALYSIS: state.get("analysis_evidence") or not self.analysis_cases,
            MENU_TRAINING: state.get("practice_judgments") or state.get("reports") or not self.practice_cases,
            # 학습 평가는 사후 문항, 사례 문항, 종합 평가를 모두 마쳐야 완료입니다 (UAT: 사후만 내도 9/9가 되던 문제).
            MENU_ASSESSMENT: self.assessment_finished(),
        }

    @property
    def assessment_flow(self):
        """사후 → 사례 → 종합 평가 3단계 흐름을 쓰는지. 기록 DB와 검토된 문항이 있을 때만 씁니다."""
        return bool(self.local_study and self.data.get("approved_quiz"))

    def assessment_steps(self):
        """평가 단계별 완료 여부. 예: {"사후 문항": True, "사례 문항": False, "종합 평가 (A·B형)": False}"""
        attempts = st.session_state.get("learning_attempts", {}).values()
        steps = {}
        if self.assessment_flow and self.post_items:
            steps["사후 문항"] = course_quiz_complete(self.post_items, self.course_responses)
        if self.assessment_flow and self.case_items:
            try:
                answered = self.local_study.quiz_answers()
            except RecordsError:
                logger.exception("사례 문항 답안 조회 실패")
                answered = {}
            steps["사례 문항"] = all(item["quiz_id"] in answered for item in self.case_items)
        steps["종합 평가 (A·B형)"] = any("report" in attempt for attempt in attempts)
        return steps

    def assessment_finished(self):
        # 종합 평가(상태값)부터 봐서, 끝나지 않았으면 기록 DB를 읽지 않습니다.
        attempts = st.session_state.get("learning_attempts", {}).values()
        return any("report" in attempt for attempt in attempts) and all(self.assessment_steps().values())

    def unlocked_step(self):
        return first_locked(self.menus, self.gates())

    def change_page(self, menu):
        allowed = menu in self.menus[:self.unlocked_step() + 1]
        if allowed and (st.session_state.learn_page != menu or st.session_state.study_view_records):
            st.session_state.learn_page = menu
            st.session_state.study_view_records = False
            st.session_state.scroll_to_page_top = True

    def next_lesson(self, label, *, check=None, ready=True, emphasis=True, not_ready=None):
        """다음 메뉴 버튼. 꺼져 있으면 바로 아래에 여는 조건을 적습니다 (UAT 4차 디자인 검토).

        emphasis=False는 그 화면에 먼저 누를 버튼(제출 등)이 따로 있을 때 씁니다. 진한 버튼은 화면에 하나만 둡니다.
        """
        index = self.menus.index(label)
        unlocked = self.unlocked_step()
        title = f"다음 · {label}"
        kind = "primary" if emphasis else "secondary"
        checks = st.session_state.get("dashboard_checkpoints", {})
        if check and not checks.get(check) and index == unlocked + 1:
            if not ready:
                st.button(title, type=kind, disabled=True)
                self._locked_reason(not_ready)
                return
            if st.button(title, type=kind):
                def complete_checkpoint(explanation):
                    st.session_state.setdefault("dashboard_checkpoints", {})[check] = True
                    self.change_page(label)
                    st.session_state.checkpoint_feedback = explanation

                checkpoint(check, complete_checkpoint)
            return
        st.button(title, type=kind, disabled=index > unlocked, on_click=self.change_page, args=(label,))
        if index > unlocked:
            self._locked_reason()

    @staticmethod
    def _locked_reason(reason=None):
        from page_guide import PAGE_GUIDES  # page_guide가 course를 불러서 여기서 늦게 불러옵니다.
        unlock = reason or PAGE_GUIDES.get(st.session_state.get("learn_page"), ((), None))[1]
        if unlock:
            st.caption(f"🔒 {unlock}")

    @staticmethod
    def lock_notice(text):
        """잠긴 내용 안내. 다른 안내 상자와 같은 모양으로 보여 줍니다 (대응 훈련만 파란 상자였음)."""
        with st.container(border=True):
            st.markdown(f"🔒 {text}")

    # ── 기록 DB ──
    def record_visit(self, case_id, *screens):
        if self.local_study:
            try:
                record_case_visit(self.local_study, case_id, *screens)
            except RecordsError:
                logger.exception("학습 위치 기록 실패 · case=%s screens=%s", case_id, ",".join(screens))
                st.warning("학습 위치를 기록하지 못했습니다. 기록 DB 연결을 확인해 주세요.")

    def practice_progress(self):
        """판단 연습 사례 중 예비 판단을 저장한 수와 전체 수. 기록 DB를 읽지 못하면 None."""
        ids = [case["id"] for case in self.cases.values()
               if case.get("hide_ai_first")
               and (case["id"] in self.practice_cases or case["id"] in self.journey_cases)]
        try:
            return sum(self.local_study.has_judgment(case_id) for case_id in ids), len(ids)
        except RecordsError:
            logger.exception("예비 판단 제출 여부 조회 실패")
            st.warning("기록 DB에서 예비 판단 제출 여부를 확인하지 못했습니다.")
            return None

    def db_course_ready(self):
        progress = self.practice_progress()
        return progress is not None and progress[0] == progress[1]

    def practice_notice(self, opens):
        """판단 연습을 모두 끝내야 열리는 화면의 안내 문구 (BUG-10)."""
        progress = self.practice_progress()
        if progress is None:
            return f"판단 연습 사례의 예비 판단을 모두 저장하면 {opens}"
        done, total = progress
        return (f"판단 연습 {total}건의 예비 판단을 **모두** 저장하면 {opens} "
                f"지금 {done}/{total}건 저장했어요. 대응 훈련이나 A~E 코일 학습의 판단 연습에서 저장할 수 있어요.")
