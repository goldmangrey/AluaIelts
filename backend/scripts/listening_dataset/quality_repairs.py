"""Explicit Book 6/11 official-notation repairs, reused by import and targeted update."""

import copy
import hashlib
import json

# The runtime and importer use the same reviewed notation rules.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.modules.listening.key_rules import apply_quality_repairs


def apply_current(root):
    """Only keys are changed; prior documents are retained under content-addressed history."""
    root = Path(root)
    old_manifest = (root / "manifest.json").read_bytes()
    archive = root / "qa/history" / hashlib.sha256(old_manifest).hexdigest()
    modified = []
    for file in sorted((root / "keys").glob("*.json")):
        key = json.loads(file.read_text())
        exam = json.loads((root / "exams" / file.name).read_text())
        patched = copy.deepcopy(key)
        apply_quality_repairs(exam, patched)
        if patched == key:
            continue
        archived = archive / "keys" / file.name
        archived.parent.mkdir(parents=True, exist_ok=True)
        if not archived.exists():
            archived.write_bytes(file.read_bytes())
        file.write_text(json.dumps(patched, ensure_ascii=False, indent=2) + "\n")
        modified.append(file.name)
    manifest = json.loads(old_manifest)
    manifest["generator_sha256"] = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(Path(__file__).parent.iterdir())
        if p.suffix in {".py", ".json"}
    }
    manifest["quality_rules_sha256"] = hashlib.sha256(
        (Path(__file__).resolve().parents[2] / "app/modules/listening/key_rules.py").read_bytes()
    ).hexdigest()
    manifest["quality_revision"] = hashlib.sha256(
        b"".join(p.read_bytes() for p in sorted((root / "keys").glob("*.json")))
    ).hexdigest()
    manifest_path = archive / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    if not manifest_path.exists():
        manifest_path.write_bytes(old_manifest)
    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return modified
