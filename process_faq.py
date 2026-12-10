"""공정 질문 도우미의 예상 질문 답변.

예상 질문에 확실히 해당하는 질문만 내장 답변으로 답하고,
여러 주제가 섞이거나 조건을 붙인 질문은 None을 돌려 AI에 넘긴다.
"""
import csv
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
import re

from app_logging import get_logger

logger = get_logger("process_faq")
FAQ_PATH = Path(__file__).resolve().parent / "process_faq.csv"

# 짧은 정의 질문은 키워드만 맞아도 답한다. 이보다 길면 예상 질문과 문장이 비슷해야 한다.
SHORT_QUESTION = 20
# 키워드가 맞은 답변이 하나일 때 필요한 예상 질문과의 문장 유사도
SIMILAR = 0.5
# 키워드가 맞은 답변이 여럿이거나 어려운 질문 표현이 있을 때 필요한 문장 유사도
VERY_SIMILAR = 0.75
# 조건·원인·위험을 묻거나 특정 사례를 묻는 표현. 정의 답변으로는 부족하니 AI에 넘긴다.
# "~면"은 표면·측면·단면·화면 같은 명사는 빼고 "크면", "높으면" 같은 조건만 잡는다.
_HARDER = re.compile(r"((?<![표측단화])면(?!적)|영향|관계|상관|만약|때문|이유|문제|위험|의심|올라|내려|증가|감소하|늘어|줄어|마모|사례|d\d{3,})")


@dataclass(frozen=True)
class FaqItem:
    category: str
    question: str
    keywords: tuple
    answer: str


def normalize(text):
    return re.sub(r"[^a-z0-9가-힣%]", "", str(text).lower())


@lru_cache(maxsize=1)
def load_faq(path=FAQ_PATH):
    with open(path, encoding="utf-8-sig", newline="") as file:
        return tuple(
            FaqItem(
                row["분류"].strip(),
                row["질문"].strip(),
                tuple(keyword for keyword in (normalize(part) for part in row["키워드"].split("|")) if keyword),
                row["답변"].strip(),
            )
            for row in csv.DictReader(file)
            if row.get("질문", "").strip() and row.get("답변", "").strip()
        )


def _default_items():
    try:
        return load_faq()
    except (OSError, KeyError, csv.Error):
        logger.exception("예상 질문 답변 파일을 읽지 못함 · %s", FAQ_PATH.name)
        return ()


def _candidates(text, items):
    """키워드가 맞은 답변들. 더 긴 키워드의 일부로만 맞은 짧은 키워드는 뺀다.

    예: "압연력과토크"가 맞았으면 그 안의 "압연력"·"토크"는 다른 답변으로 세지 않는다.
    """
    matched = [(item, keyword) for item in items for keyword in item.keywords if keyword in text]
    longer = [keyword for _, keyword in matched]
    return list(dict.fromkeys(
        item for item, keyword in matched
        if not any(keyword != other and keyword in other for other in longer)
    ))


def match_faq(question, items=None, loose=False):
    """예상 질문 답변 하나를 돌려준다. 확실하지 않으면 None.

    loose=True는 AI를 쓸 수 없을 때를 위한 것으로, 키워드가 맞은 답변 중 가장 비슷한 것을 고른다.
    """
    items = _default_items() if items is None else items
    text = normalize(question)
    if not text:
        return None
    candidates = _candidates(text, items)
    if not candidates:
        return None
    scored = sorted(
        ((SequenceMatcher(None, text, normalize(item.question)).ratio(), item) for item in candidates),
        key=lambda pair: pair[0], reverse=True,
    )
    similarity, best = scored[0]
    if loose:
        return best
    harder = bool(_HARDER.search(text))
    if similarity >= (VERY_SIMILAR if len(candidates) > 1 or harder else SIMILAR):
        return best
    if len(candidates) == 1 and not harder and len(text) <= SHORT_QUESTION:
        return best
    return None
