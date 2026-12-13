"""데이터 불러오기와 계산: UI 코드와 독립적으로 수정 가능."""
import json
from pathlib import Path
import re

BASE = Path(__file__).resolve().parent
# BUG-11: AI 결과와 정상 기준을 보여 주는 곳에 함께 붙이는 안내 문구.
AI_NOTE = "AI 예측은 참고용이에요. 이것만으로 이상이나 고장 원인을 확정하지 않아요."
# UAT: 신입이 AI 이상 점수를 확률로 읽기 쉬워서, 점수가 보이는 곳마다 같은 설명을 붙입니다.
AI_SCORE_HELP = ("모델이 이 코일을 이상에 얼마나 가깝게 봤는지 나타낸 0~1 사이 값이에요. 확률은 아니에요. "
                 "판정 기준값 이상이면 이상 경보, 미만이면 정상으로 분류해요. "
                 "기준값 바로 아래 점수는 미탐이 섞일 수 있어서 수치를 직접 확인해야 해요.")
SITE_NOTE = "실제 설비 기준 아님 · 합성 데이터로 만든 교육용 기준이에요."

VARIABLES = {
    "reduction": ("압하율", "%"),
    # 원본 값은 N, N·m입니다. 자릿수가 커서 읽기 어려워 화면에서는 MN, kN·m로 바꿔 보여 줍니다.
    "force": ("압연력", "MN"),
    "torque": ("토크", "kN·m"),
    "motor_power": ("모터 출력", "kW"),
    # 원본 공개 데이터에 롤 속도 단위가 없어 비워 둡니다. 화면에서는 "원본에 단위 없음"으로 설명합니다.
    "roll_speed": ("롤 속도", ""),
    "gap": ("롤 간격", "mm"),
}
CLASS_NAMES = {"TP": "정탐", "FP": "오탐", "FN": "미탐", "Normal": "정상 일치"}
# 교육 모듈 번호 (DB edu_module): 판단 연습 사례 목록에 이상 유형을 함께 보여 줍니다.
MODULE_NAMES = {0: "공통", 1: "전동기", 2: "베어링", 3: "작업 롤", 4: "압하율"}
ANOMALY_NAMES = {
    "Reduction": "압하율 이상",
    "Electric": "전동기 이상",
    "Bearing": "베어링 이상",
    "WorkRoll": "작업 롤 이상",
}

# data/cases.json이 없으면 저장소에 포함된 예제 데이터를 씁니다.
# (예전에는 dashboard.html 안의 데이터를 읽었고, 같은 내용을 sample_data/cases.json으로 옮겼습니다.)
SAMPLE_CASES = BASE / "sample_data" / "cases.json"


def load_cases():
    path, source = BASE / "data" / "cases.json", "cases.json"
    if not path.exists():
        path, source = SAMPLE_CASES, "예제 데이터"
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    data.setdefault("source", source)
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

def source_label(data):
    """데이터 파일과 사례 ID(D3-17034 → Dataset 3)로 출처 문구를 만듭니다."""
    datasets = sorted({int(match[1]) for case in data["cases"]
                       if (match := re.match(r"D(\d+)-", str(case["id"])))})
    parts = [data.get("source", "사례 파일")]
    if datasets:
        parts.append("TCM Dataset " + ", ".join(map(str, datasets)))
    return " · ".join(parts)


# 원본 값에 곱해 화면 단위로 바꾸는 배율. 모든 화면이 같은 단위로 보이도록 여기 한 곳에서 정합니다.
DISPLAY_SCALE = {"reduction": 100, "force": 1e-6, "torque": 1e-3}


def display_value(variable, value):
    return value * DISPLAY_SCALE.get(variable, 1)


def tension_text(value):
    """장력(원본 N)을 다른 화면과 같은 kN으로 표시합니다."""
    return f"{value / 1000:,.1f} kN"

def normal_progress(visited_stands, visited_vars):
    return len(set(visited_stands) & set(range(1, 6))), len(set(visited_vars) & set(VARIABLES))

def josa(word, with_final, without_final):
    """단어 끝 글자의 받침에 맞는 조사를 붙입니다. 예: josa("사전 문항", "을", "를") → "사전 문항을"."""
    last = word.rstrip(" ’'\"*)")[-1:] if word else ""
    final = "가" <= last <= "힣" and (ord(last) - ord("가")) % 28 != 0
    return word + (with_final if final else without_final)


def label_names(labels):
    # DB 라벨은 "Anomaly_Electric_2"처럼 앞에 Anomaly_가 붙어 있어 떼고 읽습니다.
    parts = [label.removeprefix("Anomaly_") for label in labels]
    return ", ".join(
        ANOMALY_NAMES.get(label.split("_")[0], label)
        + (f" · S{label.rsplit('_', 1)[-1]}" if label.rsplit("_", 1)[-1].isdigit() else "")
        for label in parts
    ) or "이상 없음"

def focus_observation(case, normal_p95):
    # 기존 HTML과 동일한 편차 참고 순위. 모델의 위치 예측이 아님.
    rows = [(i + 1, v, s[v]["pct"]) for i, s in enumerate(case["stands"])
            for v in normal_p95 if v in s and normal_p95[v] > 0]
    return max(rows, key=lambda x: abs(x[2]) / normal_p95[x[1]])
