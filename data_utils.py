"""데이터 불러오기와 계산: UI 코드와 독립적으로 수정 가능."""
import json
from pathlib import Path
import re

BASE = Path(__file__).resolve().parent
VARIABLES = {
    "reduction": ("압하율", "%"),
    "force": ("압연력", "N"),
    "torque": ("토크", "N·m"),
    "motor_power": ("모터 동력", "kW"),
    "roll_speed": ("롤 속도", "단위 미기재"),
    "gap": ("롤 간격", "mm"),
}
CLASS_NAMES = {"TP": "정탐", "FP": "오탐", "FN": "미탐", "Normal": "정상 일치"}
ANOMALY_NAMES = {
    "Reduction": "압하율 이상",
    "Electric": "전동기 이상",
    "Bearing": "베어링 이상",
    "WorkRoll": "작업 롤 이상",
}

def _load_bundled_cases():
    dashboard = (BASE / "dashboard.html").read_text(encoding="utf-8")
    declaration = re.search(r"^\s*const\s+D\s*=\s*(?=\{)", dashboard, re.MULTILINE)
    if declaration is None:
        raise ValueError("dashboard.html에서 교육용 예제 데이터를 찾지 못했습니다.")
    embedded, _ = json.JSONDecoder().raw_decode(dashboard, declaration.end())
    aggregate = embedded["agg"]
    return {
        "cases": embedded["cases"],
        "threshold": aggregate["final"]["thr"],
        "normal_p95": aggregate["normal_p95"],
    }


def load_cases():
    try:
        with (BASE / "data" / "cases.json").open(encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = _load_bundled_cases()
    if not data.get("cases"):
        raise ValueError("학습 사례가 없습니다.")
    for case in data["cases"]:
        if len(case["stands"]) != 5:
            raise ValueError(f"{case['id']}: 5개 스탠드 데이터가 필요합니다.")
        for stand in case["stands"]:
            for variable in VARIABLES:
                for field in ("val", "ref", "pct"):
                    if field not in stand[variable]:
                        raise ValueError(f"{case['id']}: {variable}.{field} 누락")
    return data

def display_value(variable, value):
    return value * 100 if variable == "reduction" else value

def normal_progress(visited_stands, visited_vars):
    return len(set(visited_stands) & set(range(1, 6))), len(set(visited_vars) & set(VARIABLES))

def label_names(labels):
    return ", ".join(
        ANOMALY_NAMES.get(label.split("_")[0], label)
        + (f" · Stand {label.rsplit('_', 1)[-1]}" if "_" in label else "")
        for label in labels
    ) or "이상 없음"

def focus_observation(case, normal_p95):
    # 기존 HTML과 동일한 편차 참고 순위. 모델의 위치 예측이 아님.
    rows = [(i + 1, v, s[v]["pct"]) for i, s in enumerate(case["stands"])
            for v in normal_p95 if v in s and normal_p95[v] > 0]
    return max(rows, key=lambda x: abs(x[2]) / normal_p95[x[1]])
