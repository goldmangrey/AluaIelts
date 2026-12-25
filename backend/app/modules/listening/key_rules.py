"""Reviewed interpretation of legacy official notation; snapshot identity stays immutable."""

import re


def apply_quality_repairs(exam, key):
    eid = exam["exam_id"]
    if eid in {"cambridge-11-test-02", "cambridge-11-test-04"}:
        grouped = {n for g in key["unordered_groups"] for n in g["question_numbers"]}
        answers = {a["question_number"]: a["official_answer"] for a in key["answers"]}
        for n, value in sorted(answers.items()):
            match = re.fullmatch(r"([A-K]) or ([A-K])", value)
            if not match or n in grouped:
                continue
            if answers.get(n + 1) != value:
                raise ValueError("Unpaired Cambridge 11 either-order key")
            key["unordered_groups"].append(
                {
                    "group_id": f"{eid}-quality-keyset-{n}-{n + 1}",
                    "question_numbers": [n, n + 1],
                    "expected_units": list(match.groups()),
                    "order": "unordered",
                    "distinct": True,
                    "evidence": (
                        "Explicit paired letter alternatives, task chooses two letters; LS-001"
                    ),
                }
            )
            grouped.update([n, n + 1])
        for group in key["unordered_groups"]:
            if "-quality-keyset-" in group["group_id"]:
                for answer in key["answers"]:
                    if answer["question_number"] in group["question_numbers"]:
                        answer["unordered_group"] = group["group_id"]
    if eid == "cambridge-06-test-01":
        rules = key.setdefault("within_position_rules", [])
        for number, notation, components in [
            (7, "10(am), 4.30(pm)", ["10(am)", "4.30(pm)"]),
            (19, "Monday, Thursday", ["Monday", "Thursday"]),
        ]:
            if any(r["question_number"] == number for r in rules):
                continue
            actual = next(
                a["official_answer"] for a in key["answers"] if a["question_number"] == number
            )
            if actual != notation:
                raise ValueError("Book 6 source notation changed; re-review LS-002")
            rules.append(
                {
                    "question_number": number,
                    "question_id": f"{eid}-q{number:02}",
                    "kind": "all_components_required",
                    "order": "unordered",
                    "marks": 1,
                    "components": [{"explicit_slash_forms": [v]} for v in components],
                    "source_notation": notation,
                }
            )
