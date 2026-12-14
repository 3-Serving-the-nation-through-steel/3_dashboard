import pytest

import process_faq
import study_tools
from process_faq import load_faq, match_faq

FAQ_QUESTIONS = [
    ("장력이 뭐야", "장력이 뭐예요?"),
    ("압하율?", "압하율이 뭐예요? 어떻게 계산해요?"),
    ("압연력이랑 토크 차이가 뭐예요", "압연력과 토크는 뭐가 달라요?"),
    ("오탐이 뭐예요", "정탐, 오탐, 미탐이 뭐예요?"),
    ("편차 계산법", "편차는 어떻게 계산해요?"),
    ("산세는 왜 해?", "냉간압연 전에 왜 산세를 하나요?"),
    ("정답 좀 알려줘", "평가 문제 정답 알려 주세요."),
    ("S1 출측 장력이랑 S2 입측 장력 같은 거야?", "S1 출측 장력과 S2 입측 장력은 다른 건가요?"),
    ("공정 순서 알려줘", "철강 공정 전체 순서가 어떻게 돼요?"),
]

AI_QUESTIONS = [
    "압하율이 높으면 압연력은 어떻게 변해요?",
    "장력이 너무 크면 어떤 문제가 생기나요?",
    "토크가 정상보다 15% 높고 모터 동력도 높으면 어떤 이상을 의심해야 하나요?",
    "작업 롤이 마모되면 두께에 영향이 있나요?",
    "베어링 온도가 올라가는 이유가 뭐예요?",
    "D6-15010 사례는 왜 미탐이에요?",
    "오탐과 미탐 중 뭐가 더 위험해요?",
    "압연유는 왜 써요?",
]


def test_faq_file_is_complete():
    items = load_faq()
    assert len(items) >= 30
    assert all(item.keywords and item.answer for item in items)
    assert len({item.question for item in items}) == len(items)


def test_every_expected_question_finds_its_own_answer():
    for item in load_faq():
        assert match_faq(item.question) is item, item.question


@pytest.mark.parametrize("question, expected", FAQ_QUESTIONS)
def test_simple_rephrasings_use_faq(question, expected):
    assert match_faq(question).question == expected


@pytest.mark.parametrize("question", AI_QUESTIONS)
def test_harder_questions_go_to_ai(question):
    assert match_faq(question) is None


def _ai_must_not_run(*_):
    raise AssertionError("FAQ로 답할 질문인데 AI를 호출함")


def test_faq_answer_skips_ai(monkeypatch):
    monkeypatch.setattr(study_tools, "_request_ai_answer", _ai_must_not_run)
    turn = study_tools._answer_process_question("장력이 뭐야", [], "test-key")
    assert turn["source"] == "faq"
    assert "길이 방향으로 당기는 힘" in turn["answer"]


def test_harder_question_uses_ai(monkeypatch):
    calls = []
    monkeypatch.setattr(study_tools, "_request_ai_answer", lambda q, h, k, *_: calls.append(q) or "AI 설명")
    turn = study_tools._answer_process_question(AI_QUESTIONS[0], [], "test-key")
    assert turn == {"question": AI_QUESTIONS[0], "answer": "AI 설명", "source": "ai"}
    assert calls == [AI_QUESTIONS[0]]


def test_ai_failure_falls_back_to_nearest_faq(monkeypatch):
    def fail(*_):
        raise OSError("rate limited")
    monkeypatch.setattr(study_tools, "_request_ai_answer", fail)
    turn = study_tools._answer_process_question("장력이 너무 크면 어떤 문제가 생기나요?", [], "test-key")
    assert turn["source"] == "fallback"
    assert turn["answer"].startswith("**장력이 뭐예요?**")


def test_without_key_harder_question_gets_local_answer():
    turn = study_tools._answer_process_question("압하율이 높으면 압연력은 어떻게 변해요?", [], "")
    assert turn["source"] == "local"
    assert turn["answer"]


def test_missing_faq_file_does_not_break_helper(monkeypatch, tmp_path):
    monkeypatch.setattr(process_faq, "FAQ_PATH", tmp_path / "missing.csv")
    monkeypatch.setattr(process_faq, "load_faq", lambda: load_faq(tmp_path / "missing.csv"))
    assert match_faq("장력이 뭐야") is None
    turn = study_tools._answer_process_question("장력이 뭐야", [], "")
    assert turn["source"] == "local" and "장력" in turn["answer"]


def test_gemini_key_is_used_first(monkeypatch):
    monkeypatch.setattr(study_tools, "_setting", {
        "ROLL_WATCH_GEMINI_API_KEY": "g-key", "ROLL_WATCH_OPENAI_API_KEY": "o-key"}.get)
    assert study_tools._ai_provider() == ("gemini", "g-key")


def test_gemini_request_reads_answer_and_keeps_key_out_of_url(monkeypatch):
    import io
    import json as jsonlib
    sent = {}

    def fake_urlopen(request, timeout):
        sent["url"], sent["headers"] = request.full_url, dict(request.header_items())
        sent["body"] = jsonlib.loads(request.data)
        body = {"candidates": [{"content": {"parts": [{"text": "생각", "thought": True}, {"text": "장력은 당기는 힘입니다."}]}}]}
        return io.BytesIO(jsonlib.dumps(body).encode())

    monkeypatch.setattr(study_tools, "urlopen", fake_urlopen)
    monkeypatch.setattr(study_tools, "_setting", lambda name: "")
    history = [{"question": "앞 질문", "answer": "앞 답"}]
    answer = study_tools._request_ai_answer("장력이 크면 어때요?", history, "secret-key", "gemini")
    assert answer == "장력은 당기는 힘입니다."
    assert "secret-key" not in sent["url"] and study_tools.GEMINI_DEFAULT_MODEL in sent["url"]
    assert sent["headers"]["X-goog-api-key"] == "secret-key"
    assert [c["role"] for c in sent["body"]["contents"]] == ["user", "model", "user"]
