"""가상 신입 20명으로 교육 담당자 '교육 효과' 화면의 숫자를 검증합니다 (12/14).

임시 SQLite에 가상 학습자 20명과 시험 기록(TEST_) 2명을 넣고,
화면의 사전·사후 평균, 수료율, 문항별 정답률·응답 수가 직접 계산한 값과 같은지 봅니다.
점수는 고정된 시드로 만들어 매번 같습니다. 팀 기록 DB는 쓰지 않습니다.

주의: 가상 학습자 점수는 측정 기능 검증용입니다. 교육 효과의 근거로 쓰면 안 됩니다.
"""
import numpy as np

SEED = 20261214
LEARNERS = 20


def make_cohort(items):
    """사전·사후 짝 문항과 가상 학습자 목록. 현실처럼 중도 이탈과 평가 진행 중인 학습자를 섞습니다."""
    rng = np.random.default_rng(SEED)
    pre_items = [item for item in items if item["quiz_kind"] == "사전"]
    post_by_pair = {item["pair_no"]: item for item in items if item["quiz_kind"] == "사후"}
    post_items = [post_by_pair[item["pair_no"]] for item in pre_items]
    people = []
    for n in range(LEARNERS):
        ability = rng.normal(0, 0.8)
        p_pre = 1 / (1 + np.exp(-ability))
        p_post = 1 / (1 + np.exp(-(ability + 0.85)))
        pre = [bool(rng.random() < p_pre) for _ in pre_items]
        post = [bool(rng.random() < p_post) for _ in post_items]
        # 마지막 3명은 사후 전에 그만두고, 그 앞 2명은 사후만 내고 평가(사례·종합)를 마치지 않았습니다.
        stage = "중도 이탈" if n >= LEARNERS - 3 else ("평가 진행 중" if n >= LEARNERS - 5 else "평가 완료")
        people.append({"alias": f"가상신입{n + 1:02d}", "pre": pre,
                       "post": None if stage == "중도 이탈" else post, "stage": stage})
    # 시험 기록은 집계에서 빠져야 합니다. 섞이면 바로 드러나도록 사전 만점, 사후 0점으로 넣습니다.
    for name in ("TEST_가상점검_01", "test_가상점검_02"):
        people.append({"alias": name, "pre": [True] * len(pre_items), "post": [False] * len(post_items),
                       "stage": "평가 완료", "test": True})
    return pre_items, post_items, people


def expected(pre_items, people):
    """화면과 같은 규칙으로 직접 계산한 기대값."""
    real = [person for person in people if not person.get("test")]
    both = [person for person in real if person["post"] is not None]
    finished = [person for person in both if person["stage"] == "평가 완료"]
    passed = sum(sum(person["post"]) >= 7 for person in finished)
    rows = {}
    for k, item in enumerate(pre_items):
        pre_done = [person["pre"][k] for person in real]
        post_done = [person["post"][k] for person in both]
        rows[item["question"]] = (f"{round(100 * sum(pre_done) / len(pre_done))}%",
                                  f"{round(100 * sum(post_done) / len(post_done))}%",
                                  f"{len(pre_done)}/{len(post_done)}")
    return {
        "사전·사후 모두 제출": f"{len(both)}명",
        "사전 평균": f"{sum(sum(p['pre']) for p in both) / len(both):.1f}/{len(pre_items)}",
        "사후 평균": f"{sum(sum(p['post']) for p in both) / len(both):.1f}/{len(pre_items)}",
        "수료율": f"{round(100 * passed / len(finished))}%",
        "수료 인원": f"{passed}/{len(finished)}명 수료",
        "문항": rows,
    }


def answers_for(chosen, correct):
    return [item["answer_index"] if ok else (item["answer_index"] + 1) % len(item["options"])
            for item, ok in zip(chosen, correct)]


def test_virtual_cohort_education_effect_matches_hand_count(make_app, tmp_path, monkeypatch):
    import records_db
    from db_bridge import BASE, course_quiz_items
    from records_db import open_study
    from trainer_access import _code_digest

    # 테스트 밖에서 open_study를 부르면 실제 secrets.toml(팀 외부 DB)을 읽으므로 비워 둡니다.
    monkeypatch.setattr(records_db.st, "secrets", {})
    store = open_study(tmp_path / "learning_records.db", seed_path=BASE / "local.db")
    assert store.backend_label == "로컬 SQLite"
    items = course_quiz_items(BASE / "service.db")
    cases = [item for item in items if item["quiz_kind"] == "사례"]
    pre_items, post_items, people = make_cohort(items)
    for person in people:
        learner = store.issue_session(person["alias"])
        learner.save_quiz(pre_items, answers_for(pre_items, person["pre"]))
        if person["post"] is not None:
            learner.save_quiz(post_items, answers_for(post_items, person["post"]))
        if person["stage"] == "평가 완료":
            learner.save_quiz(cases, [item["answer_index"] for item in cases])
            learner.save_assessment("A", {"report": {"score": 1}})

    app = make_app()
    code = "TESTLEAD1234ABCD"
    app.secrets["training_staff"] = {"lead": {"code": code, "all_learners": True}}
    app.session_state["training_login"] = ("lead", _code_digest(code))
    app.session_state["trainer_menu"] = "교육 효과"
    app.run()
    assert not app.exception

    want = expected(pre_items, people)
    metrics = {metric.label: metric for metric in app.metric}
    for label in ("사전·사후 모두 제출", "사전 평균", "사후 평균", "수료율"):
        assert metrics[label].value == want[label], label
    assert metrics["수료율"].delta == want["수료 인원"]

    table = next(frame.value for frame in app.dataframe if "응답 수(사전/사후)" in frame.value.columns)
    shown = {row["문항"]: (row["사전 정답률"], row["사후 정답률"], row["응답 수(사전/사후)"])
             for _, row in table.iterrows()}
    assert shown == want["문항"]

    # 시험 기록(TEST_, 대소문자 무관)은 학습자별 점수 표에도 없어야 합니다.
    scores = next(frame.value for frame in app.dataframe if "변화" in frame.value.columns)
    assert len(scores) == LEARNERS
    assert not any(name.casefold().startswith("test_") for name in scores["닉네임"])
