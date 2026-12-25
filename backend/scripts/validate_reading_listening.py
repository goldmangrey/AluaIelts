"""Offline release gate: 144 exams/5,760 positions, scoring, reachability and image integrity.

No DB/network/LLM. Run from backend: .venv/bin/python scripts/validate_reading_listening.py
Browser evidence is produced separately by web/scripts/test-reading-listening-quality.mjs.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageStat  # noqa: E402

from app.modules.listening.catalog import ListeningCatalog  # noqa: E402
from app.modules.listening.catalog import questions as listening_questions  # noqa: E402
from app.modules.listening.grading import forms  # noqa: E402
from app.modules.listening.grading import result_for as listening_result  # noqa: E402
from app.modules.reading.catalog import ReadingCatalog  # noqa: E402
from app.modules.reading.catalog import questions as reading_questions  # noqa: E402
from app.modules.reading.grading import result_for as reading_result  # noqa: E402
from scripts.reading_dataset.grading import accepted_forms  # noqa: E402


def reading_answers(exam, key):
    answers = {
        k["question_id"]: min(accepted_forms(k), key=lambda v: (len(v.split()), len(v), v))
        for k in key["answers"]
    }
    for k in key["answers"]:
        g = k["grading_group"]
        if g:
            for n, unit in zip(g["question_numbers"], g["expected_units"]):
                answers[f"{exam['id']}-q-{n:02}"] = unit[0]
    return answers


def listening_answers(exam, key):
    answers = {}
    rules = {r["question_id"]: r for r in key.get("within_position_rules", [])}
    grouped = {n for g in key["unordered_groups"] for n in g["question_numbers"]}
    for k in key["answers"]:
        qid = k["question_id"]
        if k["question_number"] in grouped:
            continue
        if qid in rules:
            answers[qid] = " ".join(
                min(
                    set().union(*(forms(v) for v in c["explicit_slash_forms"])),
                    key=lambda v: (len(v.split()), len(v), v),
                )
                for c in rules[qid]["components"]
            )
        else:
            answers[qid] = min(
                forms(k["official_answer"]), key=lambda v: (len(v.split()), len(v), v)
            )
    for group in key["unordered_groups"]:
        for n, unit in zip(group["question_numbers"], group["expected_units"]):
            answers[f"{exam['exam_id']}-q{n:02}"] = min(forms(unit), key=lambda v: (len(v), v))
    return answers


def validate():
    r = ReadingCatalog()
    listening = ListeningCatalog(audio_root=Path("/nonexistent-stage1-audio"))
    errors, fixtures, assets = [], [], {}
    expected_rules = listening.manifest.get("quality_rules_sha256")
    if (
        expected_rules
        != hashlib.sha256((ROOT / "app/modules/listening/key_rules.py").read_bytes()).hexdigest()
    ):
        errors.append({"kind": "quality_rules_hash_mismatch"})
    counts = {
        "questions": 0,
        "reading_open": 0,
        "reading_40": 0,
        "listening_40": 0,
        "listening_band": 0,
        "assets": 0,
        "reachability_failures": 0,
        "scoring_failures": 0,
    }
    for skill, exams, keys in [
        ("reading", r.exams, r.keys),
        ("listening", listening.exams, listening.keys),
    ]:
        for eid, exam in sorted(exams.items()):
            key = keys[eid]
            qmap = reading_questions(exam) if skill == "reading" else listening_questions(exam)
            opened = skill == "listening" or r.entries[eid]["enabled_for_private_practice"]
            public = json.dumps((r if skill == "reading" else listening).public_exam(exam))
            if any(
                '"' + field + '"' in public
                for field in [
                    "canonical_answer",
                    "accepted_answers",
                    "official_answer",
                    "expected_units",
                ]
            ):
                errors.append({"exam": eid, "kind": "private_key_in_public_projection"})

            counts["questions"] += len(qmap)
            assert len(qmap) == len(key["answers"]) == 40
            answers = (
                reading_answers(exam, key) if skill == "reading" else listening_answers(exam, key)
            )
            reachable = {}
            for qid, (_, g, q) in qmap.items():
                value = answers[qid]
                kind = q["answer_input_type"] if skill == "reading" else q["input_type"]
                options = (
                    q.get("options")
                    or g.get("options")
                    or (g.get("answer_bank") or {}).get("options")
                    or []
                )
                if skill == "reading" and q["type"] in ["true_false_not_given", "yes_no_not_given"]:
                    options = [
                        {"label": v}
                        for v in (
                            ["TRUE", "FALSE", "NOT GIVEN"]
                            if q["type"] == "true_false_not_given"
                            else ["YES", "NO", "NOT GIVEN"]
                        )
                    ]
                if not options and skill == "reading":
                    options = [
                        {"label": v}
                        for v in (
                            q["constraints"]["allowed_values"] or g["constraints"]["allowed_values"]
                        )
                    ]
                if (
                    skill == "reading"
                    and g["representation"] == "source_image_with_inputs"
                    and not options
                ):
                    kind = "text"  # Existing Field fallback next to the original source image.
                if kind in ["single_select", "boolean", "select"]:
                    labels = [o["label"] for o in options]
                    actual = next(
                        (label for label in labels if label.casefold() == value.casefold()), None
                    )
                    if actual is None:
                        if opened:
                            errors.append(
                                {
                                    "exam": eid,
                                    "question": qid,
                                    "kind": "unreachable",
                                    "value": value,
                                    "options": labels,
                                }
                            )
                            counts["reachability_failures"] += int(opened)
                    else:
                        value = actual
                    if (
                        skill == "reading"
                        and q["type"].startswith("matching_")
                        and not q["constraints"]["reuse_allowed"]
                        and not g["constraints"]["reuse_allowed"]
                    ):
                        for other in g["questions"]:
                            if (
                                other["id"] in reachable
                                and reachable[other["id"]] == value
                                and opened
                            ):
                                errors.append(
                                    {"exam": eid, "question": qid, "kind": "reuse_disabled"}
                                )
                                counts["reachability_failures"] += 1
                elif kind in ["multi_select"]:
                    labels = [o["label"] for o in options]
                    if not labels and skill == "listening":
                        labels = [
                            o["label"] for o in (g.get("answer_bank") or {}).get("options", [])
                        ]
                    parts = value.split() if skill == "listening" else [value]
                    if any(v.upper() not in [s.upper() for s in labels] for v in parts) and opened:
                        errors.append({"exam": eid, "question": qid, "kind": "multi_unreachable"})
                        counts["reachability_failures"] += 1
                    value = " ".join(v.upper() for v in parts)
                reachable[qid] = value
            if skill == "reading":
                snapshot = {"exam": exam, "key": key, "metadata": r.entries[eid]}

                def score(a):
                    return reading_result(snapshot, a, "full_exam", None, 120, {})

                result = score(reachable)
                total = result["raw_score"]
                counts["reading_open"] += int(opened)
                counts["reading_40"] += int(opened and total == 40)
            else:
                snapshot = {
                    "exam": exam,
                    "key": key,
                    "mode": listening.mode(eid),
                    "grading_policy": "practice-v2",
                }

                def score(a):
                    return listening_result(snapshot, a)

                result = score(reachable)
                total = result["correct_count"]
                counts["listening_40"] += int(total == 40)
                counts["listening_band"] += int(result["estimated_band"] is not None)
            if opened and total != 40:
                bad = [
                    p
                    for p in result.get("positions", result.get("questions", []))
                    if not p.get("is_correct", p.get("correct"))
                ]
                errors.append({"exam": eid, "kind": "score", "total": total, "bad": bad})
                counts["scoring_failures"] += 1
            for scenario, values in [
                ("wrong", {qid: "stage-one-invalid-answer" for qid in qmap}),
                ("blank", {}),
                (
                    "partial",
                    {
                        qid: reachable[qid] if i < 20 else "stage-one-invalid-answer"
                        for i, qid in enumerate(qmap)
                        if i < 30
                    },
                ),
            ]:
                scored = score(values)
                raw = scored.get("raw_score", scored.get("correct_count"))
                if raw != (20 if scenario == "partial" else 0):
                    errors.append({"exam": eid, "kind": scenario, "score": raw})
                    counts["scoring_failures"] += 1
            fixtures.append(
                {
                    "skill": skill,
                    "id": eid,
                    "open": opened,
                    "exam": exam,
                    "answers": reachable,
                    "result": result,
                }
            )
    for asset in r.assets.values():
        assets[r.path(asset["path"])] = asset["sha256"]
    for folder in ["assets/public", "assets/private"]:
        for file in (listening.root / folder).iterdir():
            if file.is_file():
                assets[file] = file.stem
    for file, expected in assets.items():
        data = file.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            errors.append({"asset": str(file), "kind": "asset_hash"})
        with Image.open(file) as image:
            image.load()
            if min(image.size) < 8 or max(ImageStat.Stat(image.convert("L")).stddev) < 1:
                errors.append({"asset": str(file), "kind": "blank_asset"})
        counts["assets"] += 1
    # Each source-image group and reference must have a registered public asset.
    for eid, exam in listening.exams.items():
        registered = {a["asset_id"]: a for a in exam["assets"]}
        for part in exam["parts"]:
            for g in part["groups"]:
                for aid in g["supporting_assets"]:
                    if (
                        aid not in registered
                        or not (listening.root / registered[aid]["relative_path"]).is_file()
                    ):
                        errors.append({"exam": eid, "kind": "missing_asset", "asset": aid})
                if g["presentation_mode"] == "image_backed" and not g["supporting_assets"]:
                    errors.append({"exam": eid, "kind": "missing_image_group"})
    assert counts["questions"] == 5760
    return {"counts": counts, "errors": errors}, fixtures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT.parent / "work/stage1/validation.json")
    parser.add_argument("--fixtures", type=Path)
    args = parser.parse_args()
    report, fixtures = validate()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    if args.fixtures:
        args.fixtures.parent.mkdir(parents=True, exist_ok=True)
        args.fixtures.write_text(json.dumps(fixtures, ensure_ascii=False))
    print(json.dumps(report["counts"]))
    print("Failures:", len(report["errors"]))
    sys.exit(bool(report["errors"]))
