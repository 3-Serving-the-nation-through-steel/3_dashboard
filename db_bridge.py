"""Read the frozen manufacturing snapshot from service.db."""
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from statistics import median

from data_utils import VARIABLES


BASE = Path(__file__).resolve().parent / "data"
RESULT_CODES = {"정탐": "TP", "오탐": "FP", "미탐": "FN", "정상": "Normal"}


def _approved_quiz(db, course_cases):
    items = []
    for row in db.execute(
        """SELECT q.quiz_id, q.quiz_kind, q.case_id, q.question, q.options_json,
                  q.answer_index, q.explanation
           FROM quiz_item q LEFT JOIN edu_case e USING (case_id)
           WHERE q.review_status = '교육 검토 통과' AND q.module_id IN (0, 1)
                 AND (q.case_id IS NULL OR e.status = '확정')
           ORDER BY q.quiz_id""",
    ):
        if row["case_id"] is not None and row["case_id"] not in course_cases:
            continue
        options = json.loads(row["options_json"])
        if (not isinstance(options, list) or len(options) < 2
                or not all(isinstance(option, str) for option in options)
                or not 0 <= row["answer_index"] < len(options)):
            raise ValueError(f"DB 문항 {row['quiz_id']}의 보기와 정답 번호를 확인해 주세요.")
        items.append({**dict(row), "options": options})
    return items


def _observations(db, case_id):
    values = db.execute(
        "SELECT * FROM stand_observation WHERE case_id = ? ORDER BY stand_no", (case_id,),
    ).fetchall()
    if [row["stand_no"] for row in values] != [1, 2, 3, 4, 5]:
        raise ValueError(f"{case_id}의 스탠드 1~5 관측값이 필요합니다.")
    return values


def _case(db, case_id, product_groups, candidates):
    row = db.execute(
        """SELECT r.*, c.product_id, c.dataset_id, p.thickness_entry, p.thickness_exit, p.width,
                  p.ys_entry, p.ys_exit, n.matched_case_id
           FROM v_case_result r
           JOIN coil_case c USING (case_id)
           JOIN product p ON p.product_id = c.product_id
           LEFT JOIN normal_match n ON n.eval_scheme = r.eval_scheme AND n.case_id = r.case_id
           WHERE r.eval_scheme = 'A' AND r.case_id = ?""", (case_id,),
    ).fetchone()
    if row is None or row["result"] not in RESULT_CODES:
        raise ValueError(f"평가 A의 사례 {case_id}에 활성 예측이 없습니다.")

    baseline = {
        (value["stand_no"], value["variable"]): value
        for value in db.execute(
            """SELECT stand_no, variable, median, p05, p95, n_normal FROM product_baseline
               WHERE eval_scheme = 'A' AND product_id = ?""",
            (row["product_id"],),
        )
    }
    observations = _observations(db, case_id)
    stands = []
    for point in observations:
        stand = {}
        for variable in VARIABLES:
            limits = baseline[point["stand_no"], variable]
            ref = limits["median"]
            current = point[variable]
            stand[variable] = {"val": current, "ref": ref, "pct": (current - ref) / ref * 100 if ref else 0,
                               "p05": limits["p05"], "p95": limits["p95"], "n": limits["n_normal"]}
        stands.append(stand)
    normal = None
    if row["matched_case_id"]:
        normal = {
            "id": row["matched_case_id"],
            "stands": [
                {variable: point[variable] for variable in VARIABLES}
                for point in _observations(db, row["matched_case_id"])
            ],
        }
    labels = [
        result[0] for result in db.execute(
            "SELECT label_name FROM anomaly_label WHERE case_id = ? ORDER BY label_name", (case_id,),
        )
    ]
    candidate = candidates.get(case_id)
    return {
        "id": case_id, "prod": product_groups[row["product_id"]], "product_id": row["product_id"],
        "dataset_id": row["dataset_id"], "candidate_status": candidate["status"] if candidate else None,
        "entry": {"thickness": row["thickness_entry"], "width": int(row["width"]), "ys": row["ys_entry"]},
        "exit": {"thickness": row["thickness_exit"], "ys": row["ys_exit"]},
        "p": row["score"], "pred": bool(row["pred_label"]), "kind": RESULT_CODES[row["result"]],
        "labels": labels, "stands": stands, "normal": normal,
        "physical": [{column: point[column] for column in
                      ("tension_in", "tension_out", "work_roll_diam", "work_roll_mileage")} for point in observations],
        "tension": [observations[0]["tension_in"], *(point["tension_out"] for point in observations)],
        "hide_ai_first": bool(candidate and candidate["hide_ai_first"]),
    }


def load_service_cases(path, assessment_ids):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        run = db.execute(
            """SELECT model_name, model_version, threshold, decision_rule FROM model_run
               WHERE eval_scheme = 'A' AND is_active = 1""",
        ).fetchone()
        if run is None:
            raise ValueError("service.db에 활성 평가 A 모델이 없습니다.")
        candidates = {
            row["case_id"]: row for row in db.execute(
                """SELECT e.case_id, e.hide_ai_first, e.status, m.key_variable
                   FROM edu_case e JOIN edu_module m USING (module_id)
                   JOIN v_case_result r ON r.case_id = e.case_id
                     AND r.eval_scheme = 'A' AND r.pred_label IS NOT NULL
                   WHERE e.module_id IN (0, 1) AND e.status IN ('후보', '확정')
                   ORDER BY e.module_id, e.sort_order""",
            )
        }
        product_groups = {
            row[0]: i for i, row in enumerate(db.execute(
                "SELECT DISTINCT product_id FROM coil_case WHERE load_reason = '평가 A' ORDER BY product_id",
            ))
        }
        ranges = defaultdict(list)
        for variable, center, low, high in db.execute(
            "SELECT variable, median, p05, p95 FROM product_baseline WHERE eval_scheme = 'A'",
        ):
            if center:
                ranges[variable].append(max(abs(low - center), abs(high - center)) / abs(center) * 100)

        available = dict.fromkeys([*candidates, *sorted(assessment_ids)])
        cases = [_case(db, case_id, product_groups, candidates) for case_id in available]
        for case in cases:
            if any(value is None for value in case["tension"]):
                case["tension"] = []
        practice = {
            case["id"]: (case, candidates[case["id"]]["key_variable"])
            for case in cases if case["hide_ai_first"]
        }
        # Select a stand to discuss by observed deviation, without using the original fault label.
        guided = {
            case_id: (
                max(range(1, 6), key=lambda stand: abs(case["stands"][stand - 1][variable]["pct"])),
                variable,
            )
            for case_id, (case, variable) in practice.items() if variable in VARIABLES
        }
        materials = [
            dict(row) for row in db.execute(
                """SELECT DISTINCT content_id, version, title, body_md, source_ref, site_approval
                   FROM v_public_content ORDER BY content_id, version""",
            )
        ]
        return {
            "cases": cases, "threshold": run["threshold"], "guided_cases": guided,
            "model": f"{run['model_name']} {run['model_version']}", "decision_rule": run["decision_rule"],
            "normal_p95": {variable: max(median(samples), .01) for variable, samples in ranges.items()},
            "materials": materials, "approved_quiz": _approved_quiz(db, candidates),
        }


def case_materials(path, labels):
    keys = tuple(dict.fromkeys(("NO_LABEL", *labels)))
    placeholders = ", ".join("?" for _ in keys)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            f"""SELECT DISTINCT e.content_id, e.version, e.title, e.review_status,
                       e.reviewer, e.reviewed_at, e.author, e.source_ref, e.site_approval, p.body_md,
                       m.review_status AS mapping_status
                FROM label_content_mapping m JOIN edu_content e
                  ON e.content_id=m.content_id AND e.version=m.content_version
                LEFT JOIN v_public_content p ON p.label_name=m.label_name
                  AND p.content_id=e.content_id AND p.version=e.version
                WHERE m.label_name IN ({placeholders}) AND e.deleted_at IS NULL
                ORDER BY e.content_id, e.version""", keys,
        )
        chosen = {}
        for row in map(dict, rows):
            key = (row["content_id"], row["version"])
            if key not in chosen or row["body_md"]:
                chosen[key] = row
        return list(chosen.values())


def nearby_observations(path, case_id, stand, variable):
    if variable not in VARIABLES:
        raise ValueError("알 수 없는 공정 변수입니다.")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute(
            f"""SELECT other.seq, s."{variable}"
                FROM coil_case src
                JOIN stand_observation base ON base.case_id=src.case_id AND base.stand_no=?
                JOIN coil_case other ON other.dataset_id=src.dataset_id AND other.seq BETWEEN src.seq-30 AND src.seq+30
                JOIN stand_observation s ON s.case_id=other.case_id AND s.stand_no=base.stand_no AND s.roll_campaign=base.roll_campaign
                WHERE src.case_id=? ORDER BY other.seq""", (stand, case_id),
        ).fetchall()
