"""Hash-bound Reading quality overlays, after the existing fidelity repairs.

Apply to newly generated catalog artifacts only; never migrate learner snapshots.
"""

import copy
import hashlib
import json
from pathlib import Path


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def apply_quality_repairs(exam, key):
    data = json.loads(Path(__file__).with_suffix(".json").read_text())
    from engine import ROOT

    targets = {g["id"]: g for p in exam["passages"] for g in p["question_groups"]}
    targets.update({k["question_id"]: k for k in key["answers"]})
    for row in data["repairs"]:
        if row["exam_id"] != exam["id"]:
            continue
        pdf = ROOT / row["pdf"]["path"]
        if hashlib.sha256(pdf.read_bytes()).hexdigest() != row["pdf"]["sha256"]:
            raise ValueError("Quality source PDF changed")
        target = targets[row["target_id"]]
        current = fingerprint(target)
        if current == row["after_sha256"]:
            continue
        if current not in {row["before_sha256"], row.get("regenerated_sha256")}:
            raise ValueError("Quality repair is stale: " + row["target_id"])
        if fingerprint(row["set"]) != row["after_sha256"]:
            raise ValueError("Quality repair payload changed")
        target.clear()
        target.update(copy.deepcopy(row["set"]))


def apply_current(root):
    """Publish reviewed overlays only; preserve prior artifacts and recompute catalog hashes."""
    from engine import digest, write

    root = Path(root)
    manifest = json.loads((root / "manifest.json").read_text())
    history = root / "qa/history" / manifest["content_revision"]
    modified = []
    for entry in manifest["exams"]:
        exam = json.loads((root / entry["exam_path"]).read_text())
        key = json.loads((root / entry["answer_key_path"]).read_text())
        previous = fingerprint([exam, key])
        apply_quality_repairs(exam, key)
        if fingerprint([exam, key]) == previous:
            continue
        for name, value in [(entry["exam_path"], exam), (entry["answer_key_path"], key)]:
            archive = history / name
            archive.parent.mkdir(parents=True, exist_ok=True)
            if not archive.exists():
                archive.write_bytes((root / name).read_bytes())
            write(root / name, value)
        entry["sha256"] = digest(root / entry["exam_path"])
        entry["answer_key_sha256"] = digest(root / entry["answer_key_path"])
        modified.append(entry["id"])
    manifest["generator_sha256"] = {
        p.name: digest(p)
        for p in sorted(Path(__file__).parent.iterdir())
        if p.suffix in {".py", ".json", ".txt"}
    }
    manifest["content_revision"] = hashlib.sha256(
        json.dumps(
            {
                "sources": manifest["sources"],
                "exams": manifest["exams"],
                "generator": manifest["generator_sha256"],
                "schemas": manifest["schema_sha256"],
                "retained_assets": manifest.get("retained_assets", []),
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    write(root / "manifest.json", manifest)
    corrections = root / "corrections.jsonl"
    existing = [json.loads(line) for line in corrections.read_text().splitlines() if line]
    existing = [row for row in existing if row.get("kind") != "reading_quality_v1"]
    records = json.loads(Path(__file__).with_suffix(".json").read_text())["repairs"]
    existing += [dict(row, kind="reading_quality_v1") for row in records]
    corrections.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in existing))
    return modified


if __name__ == "__main__":
    import argparse
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply-current", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    args = parser.parse_args()
    os.environ["ALUA_READING_SOURCE_ROOT"] = str(args.source_root.resolve())
    print(json.dumps({"modified_exams": apply_current(args.apply_current)}))
