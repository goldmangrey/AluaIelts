"""Offline byte verification and fail-closed, non-AI question moments.

Run with python -m app.modules.listening.provenance --audio-root ... --output ...
Integrity does NOT approve semantic alignment. Approvals must bind actual hashes.
"""

import argparse
import hashlib
import json
import math
import os
import re
import tempfile
from pathlib import Path

from app.core.exceptions import AluaError, ConflictError, ValidationError
from app.modules.listening.catalog import CONTENT, ListeningCatalog, audio_mime, digest, questions

PROVENANCE = CONTENT / "listening_audio_v1/shared_audio_provenance.json"
TRANSCRIPTS = CONTENT / "listening_transcripts_v1"


def file_signature(path):
    stat = path.stat()
    return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]


def sha256_file(path):
    before = file_signature(path)
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    if before != file_signature(path):
        raise ValueError("Source changed while verifying")
    return h.hexdigest(), before


def approved(value):
    return (
        isinstance(value, dict)
        and value.get("verified") is True
        and value.get("method") == "human_audio_review"
        and isinstance(value.get("evidence_ref"), str)
        and bool(value["evidence_ref"].strip())
    )


def validate_segments(doc, duration):
    if (
        type(duration) not in (int, float)
        or not math.isfinite(duration)
        or not 0 < duration <= 86400
    ):
        raise ValueError("Invalid audio duration")
    previous = -1.0
    seen = set()
    for s in doc["segments"]:
        if (
            not isinstance(s["id"], str)
            or not s["id"]
            or s["id"] in seen
            or not isinstance(s["text"], str)
            or not s["text"].strip()
            or any(
                type(s[k]) not in (int, float) or not math.isfinite(s[k]) for k in ("start", "end")
            )
            or not 0 <= s["start"] < s["end"] <= duration
            or s["start"] < previous
        ):
            raise ValueError("Invalid transcript segments")
        previous = s["start"]
        seen.add(s["id"])
    if not seen or doc.get("complete") is not True:
        raise ValueError("Incomplete transcript")


def question_digest(exam, key, question_id):
    part, group, question = questions(exam)[question_id]
    answer = next(a for a in key["answers"] if a["question_id"] == question_id)
    return digest(
        {
            "exam_id": exam["exam_id"],
            "part": part["part_number"],
            "group": group,
            "question": question,
            "key": answer,
        }
    )


def verified_interval(mapping, doc, duration):
    if not approved(mapping):
        raise ValueError("Question mapping has no reviewed evidence")
    ids = mapping["segment_ids"]
    segments = doc["segments"]
    if not isinstance(ids, list) or not ids or len(set(ids)) != len(ids):
        raise ValueError("Invalid segment IDs")
    positions = [next(i for i, s in enumerate(segments) if s["id"] == sid) for sid in ids]
    if positions != list(range(positions[0], positions[0] + len(ids))):
        raise ValueError("Non-contiguous evidence")
    start, end = segments[positions[0]]["start"], segments[positions[-1]]["end"]
    if not 0 <= start < end <= duration or end - start > 60:
        raise ValueError("Invalid moment bounds")
    return start, end


def build_manifest(catalog, transcript_root=TRANSCRIPTS, approvals=None):
    """Strict all-or-nothing offline verifier. Never alters source assets."""
    from app.modules.listening.ai_review import probe_duration

    approvals = approvals or {"items": []}
    approvals_by_key = {}
    for a in approvals["items"]:
        k = (a["exam_identity"], a["part"])
        if k in approvals_by_key:
            raise ValueError("Duplicate approval")
        approvals_by_key[k] = a
    transcript_manifest = json.loads((transcript_root / "manifest.json").read_bytes())
    expected = {}
    for row in transcript_manifest["items"]:
        if row["file"] in expected:
            raise ValueError("Duplicate transcript mapping")
        expected[row["file"]] = row["sha256"]
    items = []
    identities = set()
    for eid, parts in sorted(catalog.audio.items()):
        for part, audio in sorted(parts.items()):
            label = f"{eid} part {part} ({audio['relative_path']})"
            try:
                path = catalog.audio_path(audio)
                if audio_mime(path) != audio["mime_type"]:
                    raise ValueError("Unexpected audio container")
                audio_hash, signature = sha256_file(path)
            except (AluaError, OSError, ValueError) as exc:
                raise ValueError(f"{label}: {exc}") from exc
            file_id = tuple(signature[:2])
            if file_id in identities:
                raise ValueError(f"Ambiguous audio mapping: {label}")
            identities.add(file_id)
            if audio.get("sha256") and audio["sha256"] != audio_hash:
                raise ValueError(f"Audio SHA-256 mismatch: {eid} part {part}")
            if signature[2] != audio["byte_size"]:
                raise ValueError("Audio size differs from trusted inventory")
            duration = probe_duration(str(path), signature[2], signature[3])
            if file_signature(path) != signature:
                raise ValueError(f"Audio changed while probing: {eid} part {part}")
            if duration is None:
                raise ValueError("Unknown audio duration")
            name = (
                f"cambridge-{audio['book']:02}-test-{audio['printed_test_number']:02}-"
                f"part-{part:02}.json"
            )
            raw = (transcript_root / name).read_bytes()
            transcript_hash = hashlib.sha256(raw).hexdigest()
            if expected.get(name) != transcript_hash:
                raise ValueError("Transcript manifest mismatch")
            doc = json.loads(raw)
            if (doc["book"], doc["test"], doc["section"]) != (
                audio["book"],
                audio["printed_test_number"],
                part,
            ):
                raise ValueError("Transcript source identity mismatch")
            if Path(doc["source_audio"]).stem != path.stem:
                raise ValueError("Transcript audio identity mismatch")
            validate_segments(doc, duration)
            approval = approvals_by_key.pop((eid, part), {})
            if approval and (
                approval.get("audio_sha256") != audio_hash
                or approval.get("transcript_sha256") != transcript_hash
            ):
                raise ValueError("Approval refers to different source bytes")
            alignment = approval.get("alignment", {"verified": False})
            if alignment.get("verified") and not approved(alignment):
                raise ValueError("Alignment approval lacks evidence")
            moments = []
            seen = set()
            for m in approval.get("moments", []):
                if not approved(alignment):
                    raise ValueError("Moments require reviewed audio/transcript alignment")
                qid = m["question_identity"]
                p, _, q = questions(catalog.exams[eid])[qid]
                if (
                    qid in seen
                    or p["part_number"] != part
                    or m["question_digest"]
                    != question_digest(catalog.exams[eid], catalog.keys[eid], qid)
                ):
                    raise ValueError("Question mapping mismatch")
                seen.add(qid)
                start, end = verified_interval(m, doc, duration)
                moments.append(
                    {**m, "question_number": q["question_number"], "start": start, "end": end}
                )
            items.append(
                {
                    "exam_identity": eid,
                    "part": part,
                    "relative_path": audio["relative_path"],
                    "audio_sha256": audio_hash,
                    "byte_size": signature[2],
                    "file_signature": signature,
                    "transcript_file": name,
                    "transcript_sha256": transcript_hash,
                    "duration": duration,
                    "file_integrity_verified": True,
                    "alignment": alignment,
                    "moments": sorted(moments, key=lambda m: m["question_identity"]),
                }
            )
    if approvals_by_key:
        raise ValueError("Approval has unknown exam/part")
    return {
        "version": 2,
        "items": items,
        "coverage": {
            "verified_files": len(items),
            "aligned_parts": sum(approved(i["alignment"]) for i in items),
            "verified_questions": sum(len(i["moments"]) for i in items),
        },
    }


def binding_for(
    catalog, exam_id, part, audio, manifest_path=PROVENANCE, transcript_root=TRANSCRIPTS
):
    """Bounded request-time reads; audio bytes are scanned ONLY by the offline tool."""
    manifest = json.loads(manifest_path.read_bytes())
    matches = [i for i in manifest["items"] if (i["exam_identity"], i["part"]) == (exam_id, part)]
    if manifest.get("version") != 2 or len(matches) != 1:
        raise ValueError("Missing/ambiguous provenance")
    item = matches[0]
    if item.get("file_integrity_verified") is not True or not approved(item.get("alignment")):
        raise ValueError("Unverified alignment")
    if not all(
        re.fullmatch(r"[0-9a-f]{64}", item[field])
        for field in ("audio_sha256", "transcript_sha256")
    ):
        raise ValueError("Invalid manifest digest")
    if item["relative_path"] != audio["relative_path"] or item["file_signature"] != file_signature(
        catalog.audio_path(audio)
    ):
        raise ValueError("Audio changed; rerun offline verification")
    name = item["transcript_file"]
    if Path(name).name != name:
        raise ValueError("Invalid transcript path")
    raw = (transcript_root / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != item["transcript_sha256"]:
        raise ValueError("Transcript changed")
    entries = json.loads((transcript_root / "manifest.json").read_bytes())["items"]
    if [e["sha256"] for e in entries if e["file"] == name] != [item["transcript_sha256"]]:
        raise ValueError("Transcript manifest changed")
    doc = json.loads(raw)
    if (doc["book"], doc["test"], doc["section"]) != (
        audio["book"],
        audio["printed_test_number"],
        part,
    ) or Path(doc["source_audio"]).stem != Path(audio["relative_path"]).stem:
        raise ValueError("Transcript source identity mismatch")
    validate_segments(doc, item["duration"])
    return item, doc


def question_moment(service, uid, aid, number):
    with service.transaction(uid) as session:
        row = service.owned(session, uid, aid)
        if row.status != "submitted" or not row.result:
            raise ConflictError("Finish the attempt before review.")
        saved = next((q for q in row.result["questions"] if q["question_number"] == number), None)
        if not saved or saved.get("correct") is not True or saved.get("grading_issue"):
            raise ValidationError("A scored correct answer is required.")
        snapshot = row.snapshot
    try:
        eid = snapshot["exam"]["exam_id"]
        qid = saved["question_id"]
        part = questions(snapshot["exam"])[qid][0]["part_number"]
        audio = snapshot["audio"].get(str(part), snapshot["audio"].get(part))
        binding, doc = binding_for(service.catalog, eid, part, audio, PROVENANCE, TRANSCRIPTS)
        matches = [m for m in binding["moments"] if m["question_identity"] == qid]
        if len(matches) != 1:
            return {"moment": None}
        m = matches[0]
        if (
            m["question_digest"] != question_digest(snapshot["exam"], snapshot["key"], qid)
            or m["question_number"] != number
        ):
            return {"moment": None}
        start, end = verified_interval(m, doc, binding["duration"])
        return {
            "moment": {
                "exam_id": eid,
                "question_number": number,
                "part": part,
                "start": start,
                "end": end,
                "source_version": digest(binding),
            }
        }
    except (OSError, ValueError, KeyError, TypeError, StopIteration, AluaError):
        return {"moment": None}


def write_manifest(output, manifest):
    """Publish a complete report atomically, refusing to replace any existing path."""
    fd, temp = tempfile.mkstemp(dir=output.parent, prefix=".audio-provenance-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(manifest, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
        os.link(temp, output)
    finally:
        Path(temp).unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--approvals", type=Path)
    args = parser.parse_args()
    approvals = json.loads(args.approvals.read_bytes()) if args.approvals else None
    inventory = json.loads((CONTENT / "listening_audio_v1/audio_manifest.json").read_bytes())[
        "items"
    ]
    identities = [(i["exam_id"], i["part_number"]) for i in inventory]
    if len(identities) != len(set(identities)):
        raise ValueError("Duplicate inventory identity")
    manifest = build_manifest(ListeningCatalog(audio_root=args.audio_root), approvals=approvals)
    write_manifest(args.output, manifest)
    print(json.dumps(manifest["coverage"], sort_keys=True))


if __name__ == "__main__":
    main()
