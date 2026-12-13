"""DB 교육 자료와 문항 해설에 남아 있는 내부 코드명을 학습자용 말로 바꿔 보여 줍니다 (UAT 광우님 피드백).

DB 원문은 그대로 두고 화면에 보일 때만 바꿉니다. 교육 담당자·검토용 원문은 DB에서 확인합니다.
"""
import re

MATERIAL_NAMES = {
    "EDU-00": "공통 자료",
    "EDU-01": "전동기 자료",
    "EDU-02": "베어링 자료",
    "EDU-03": "작업 롤 자료",
    "EDU-04": "압하율 자료",
}

_REPLACEMENTS = (
    # "같은 데이터(평가 A)에서는"처럼 앞말이 이미 뜻을 설명하는 괄호는 지웁니다.
    (re.compile(r"\s?\(평가 [AB]\)"), ""),
    (re.compile(r"평가 A(?:\(D3\))?(?: 시험)?"), "학습에 쓴 데이터"),
    (re.compile(r"평가 B(?:\(D6\))?(?: 시험)?"), "처음 보는 데이터"),
    (re.compile(r"RFbaseline[\w.·]*(?:\s?v0(?:\.\d+)?)?(?:\.csv)?"), "AI 예측 모델"),
    (re.compile(r"공통 모듈"), "공통 자료"),
    (re.compile(r"단위 미기재"), "원본에 단위 없음"),
    # 3D 그림·버튼은 S1~S5라고 부르므로 DB 문항의 "Stand 2"도 S2로 맞춥니다 (UAT 4차 디자인 검토).
    (re.compile(r"\bStand\s*([1-5])"), r"S\1"),
    (re.compile(r"EDU-0\d"), lambda match: MATERIAL_NAMES.get(match.group(), "교육 자료")),
)


def plain(text):
    """문항 해설, 출처처럼 짧은 글의 내부 코드명을 바꿉니다."""
    if not text:
        return text
    for pattern, replacement in _REPLACEMENTS:
        text = pattern.sub(replacement, text)
    return text


def material_body(body):
    """교육 자료 본문: 검토용 '근거' 절과 '※ 사례 번호' 메모를 빼고 내부 코드명을 바꿉니다."""
    lines, skipping = [], False
    for line in (body or "").splitlines():
        if line.startswith("## "):
            skipping = bool(re.match(r"##\s*\d+\.\s*근거", line))
        if skipping or line.startswith("※ 사례 번호"):
            continue
        lines.append(line)
    return plain("\n".join(lines))


def material_title(item):
    return plain(item["title"])
