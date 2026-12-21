"""Reconcile exported Oracle measurements offline into a non-runtime evidence report."""

import argparse
import hashlib
import json
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

from app.modules.listening.catalog import CONTENT
from app.modules.listening.provenance import TRANSCRIPTS, validate_segments, write_manifest

AUDIO_INVENTORY = CONTENT / "listening_audio_v1/audio_manifest.json"
ORACLE_ROOT = "/opt/alua/shared/listening/audio/"
DIGEST = re.compile(r"[0-9a-fA-F]{64}")
REPORT_SCHEMA = "alua-listening-operator-reconciliation-v1"


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def strict_json(raw, *, decimals=False):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError(f"Invalid JSON number: {value}")

    return json.loads(
        raw,
        object_pairs_hook=unique,
        parse_constant=reject_constant,
        **({"parse_float": Decimal} if decimals else {}),
    )


def safe_relative(path):
    return (
        isinstance(path, str)
        and not any(part in {"", ".", ".."} for part in path.split("/"))
        and not any(ord(char) < 32 or char == "\\" for char in path)
    )


def index_inventory(raw):
    doc = strict_json(raw)
    if doc["version"] != 1:
        raise ValueError("Unsupported audio inventory version")
    paths = {}
    identities = set()
    audio_ids = set()
    for row in doc["items"]:
        path, identity = row["relative_path"], (row["exam_id"], row["part_number"])
        aid = row["audio_id"]
        if (
            not safe_relative(path)
            or path in paths
            or identity in identities
            or aid in audio_ids
            or type(row["part_number"]) is not int
            or not 1 <= row["part_number"] <= 4
            or aid != f"{identity[0]}-part-{identity[1]:02}"
        ):
            raise ValueError(f"Invalid or ambiguous inventory entry: {path}")
        paths[path] = row
        identities.add(identity)
        audio_ids.add(aid)
    return paths


def index_transcripts(raw):
    doc = strict_json(raw)
    if doc["version"] != 1:
        raise ValueError("Unsupported transcript manifest version")
    entries = {}
    for row in doc["items"]:
        name, digest = row["file"], row["sha256"]
        if (
            not safe_relative(name)
            or "/" in name
            or name in entries
            or not DIGEST.fullmatch(digest)
        ):
            raise ValueError(f"Invalid or duplicate transcript manifest entry: {name}")
        entries[name] = row
    return entries


class ReportRows:
    def __init__(self):
        self.values = {}
        self.paths = set()
        self.errors = []
        self.duplicates = 0
        self.count = 0

    def add(self, path, value, error=None, *, duplicate_identity=False):
        self.count += 1
        if (path is not None and path in self.paths) or duplicate_identity:
            self.duplicates += 1
            error = "duplicate path or exam/part"
        if path is not None:
            self.paths.add(path)
        if error:
            self.errors.append(f"record {self.count} ({str(path)[:300]!r}): {error}")
        else:
            self.values[path] = value

    def stats(self, inventory):
        missing = sorted(inventory.keys() - self.values.keys())
        return {
            "records": self.count,
            "valid_records": len(self.values),
            "invalid_records": len(self.errors),
            "duplicate_records": self.duplicates,
            "missing_identities": len(missing),
            "diagnostics": [*self.errors[:20], *(f"missing: {p}" for p in missing[:20])],
        }


def parse_checksums(raw, inventory):
    rows = ReportRows()
    for line in raw.decode("utf-8").removesuffix("\n").split("\n"):
        checksum, sep, absolute = line.partition("  ")
        path = absolute.removeprefix(ORACLE_ROOT) if absolute.startswith(ORACLE_ROOT) else None
        error = None
        if not sep or not DIGEST.fullmatch(checksum):
            error = "expected 64 hexadecimal characters and two spaces"
        elif not safe_relative(path):
            error = "path outside Oracle audio root or noncanonical path"
        elif path not in inventory:
            error = "unexpected inventory path"
        elif inventory[path].get("sha256") and inventory[path]["sha256"] != checksum.lower():
            error = "checksum conflicts with local inventory"
        rows.add(path, checksum.lower(), error)
    return rows


def parse_durations(raw, inventory):
    doc = strict_json(raw, decimals=True)
    if (
        not isinstance(doc, dict)
        or set(doc) != {"verified_count", "error_count", "files", "errors"}
        or type(doc["verified_count"]) is not int
        or type(doc["error_count"]) is not int
        or not isinstance(doc["files"], list)
        or doc["verified_count"] != len(doc["files"])
        or doc["error_count"] != 0
        or doc["errors"] != []
    ):
        raise ValueError("Unexpected duration report schema or operator measurement errors")
    rows = ReportRows()
    identities = set()
    for row in doc["files"]:
        if not isinstance(row, dict) or set(row) != {
            "exam_id",
            "part_number",
            "relative_path",
            "duration_seconds",
        }:
            rows.add(None, None, "unexpected duration record fields")
            continue
        path, duration = row["relative_path"], row["duration_seconds"]
        exam, part = row["exam_id"], row["part_number"]
        identity = (exam, part) if isinstance(exam, str) and type(part) is int else None
        duplicate = identity is not None and identity in identities
        if identity is not None:
            identities.add(identity)
        error = None
        if not safe_relative(path) or path not in inventory:
            error = "unexpected or noncanonical inventory path"
        elif identity != (inventory[path]["exam_id"], inventory[path]["part_number"]):
            error = "exam/part does not match exact inventory path"
        elif type(duration) not in (int, Decimal) or not (
            0 < duration <= 86400 and Decimal(duration).as_tuple().exponent >= -3
        ):
            error = "duration must be positive seconds with at most millisecond precision"
        rows.add(
            path if isinstance(path, str) else None, duration, error, duplicate_identity=duplicate
        )
    return rows


def trailing_overruns(doc, duration):
    failures = []
    for index, segment in enumerate(doc["segments"]):
        if not isinstance(segment, dict) or type(segment.get("end")) not in (int, float):
            continue
        end = Decimal(str(segment["end"]))
        if end.is_finite() and end > duration:
            failures.append(
                {
                    "segment": segment,
                    "previous_segment": doc["segments"][index - 1] if index else None,
                    "overrun_seconds": str(end - duration),
                    "suggested_listen_seconds": [str(max(0, duration - 45)), str(duration)],
                    "final_spoken_phrase_verified": False,
                    "human_review_required": True,
                }
            )
    return failures


def reconcile(
    checksums,
    durations,
    *,
    release,
    inventory_raw,
    transcript_root,
    release_inventory_raw=None,
    release_transcripts_raw=None,
    expected_count=288,
):
    inventory = index_inventory(inventory_raw)
    if len(inventory) != expected_count:
        raise ValueError(f"Expected {expected_count} inventory entries, got {len(inventory)}")
    transcript_raw = (transcript_root / "manifest.json").read_bytes()
    transcripts = index_transcripts(transcript_raw)
    old_inventory = (
        index_inventory(release_inventory_raw) if release_inventory_raw is not None else None
    )
    old_transcripts = (
        index_transcripts(release_transcripts_raw) if release_transcripts_raw is not None else None
    )
    for label, source, local in (
        ("release audio inventory", old_inventory, inventory),
        ("release transcript manifest", old_transcripts, transcripts),
    ):
        if source is not None and source.keys() - local.keys():
            unknown = sorted(source.keys() - local.keys())
            raise ValueError(f"{label} contains {len(unknown)} unknown entries: {unknown[:10]}")

    hashes = parse_checksums(checksums, inventory)
    lengths = parse_durations(durations, inventory)
    stats = {"sha256": hashes.stats(inventory), "durations": lengths.stats(inventory)}
    if any(s["invalid_records"] or s["missing_identities"] for s in stats.values()):
        raise ValueError(json.dumps(stats, ensure_ascii=False))

    items = []
    for path, audio in sorted(inventory.items()):
        duration = lengths.values[path]
        name = audio["audio_id"] + ".json"
        expected = transcripts.get(name, {}).get("sha256")
        entry = {
            "audio_id": audio["audio_id"],
            "exam_identity": audio["exam_id"],
            "part": audio["part_number"],
            "relative_path": path,
            "audio_sha256": hashes.values[path],
            "operator_duration_seconds": str(duration),
            "local_inventory_byte_size": audio["byte_size"],
            "on_host_reverified": False,
            "transcript_file": name,
            "transcript_sha256": None,
            "local_transcript_digest_matched": False,
            "release_inventory_match": None
            if old_inventory is None
            else (old_inventory.get(path) == audio),
            "release_transcript_match": None,
            "alignment": {"verified": False},
            "moments": [],
            "runtime_eligible": False,
        }
        try:
            raw = (transcript_root / name).read_bytes()
            entry["transcript_sha256"] = sha256(raw)
            if entry["transcript_sha256"] != expected:
                raise ValueError("Local transcript digest differs from manifest")
            entry["local_transcript_digest_matched"] = True
            doc = strict_json(raw)
            if (doc["book"], doc["test"], doc["section"]) != (
                audio["book"],
                audio["printed_test_number"],
                audio["part_number"],
            ) or Path(doc["source_audio"]).stem != Path(path).stem:
                raise ValueError("Transcript source identity mismatch")
            try:
                validate_segments(doc, float(duration))
            except ValueError:
                entry["overruns"] = trailing_overruns(doc, duration)
                raise
            entry["structure"] = "passed"
        except (OSError, ValueError, KeyError, TypeError) as exc:
            entry["structure"] = "quarantined"
            entry["reason"] = exc.strerror if isinstance(exc, OSError) else str(exc)

        if old_transcripts is not None:
            entry["release_transcript_match"] = (
                entry["local_transcript_digest_matched"]
                and old_transcripts.get(name, {}).get("sha256") == entry["transcript_sha256"]
            )
        matches = (entry["release_inventory_match"], entry["release_transcript_match"])
        entry["source_version"] = (
            "incompatible" if False in matches else "unconfirmed" if None in matches else "matched"
        )
        items.append(entry)

    return {
        "schema": REPORT_SCHEMA,
        "origin": {
            "kind": "operator_export",
            "reported_release": release,
            "audio_root": ORACLE_ROOT,
            "sha256_report_digest": sha256(checksums),
            "duration_report_digest": sha256(durations),
            "local_inventory_digest": sha256(inventory_raw),
            "local_transcript_manifest_digest": sha256(transcript_raw),
            "release_inventory_digest": (
                sha256(release_inventory_raw) if release_inventory_raw is not None else None
            ),
            "release_transcript_manifest_digest": (
                sha256(release_transcripts_raw) if release_transcripts_raw is not None else None
            ),
        },
        "inputs": stats,
        "coverage": {
            "expected_audio": len(inventory),
            "operator_audio_measurements": len(items),
            "local_transcript_digests_matched": sum(
                i["local_transcript_digest_matched"] for i in items
            ),
            "structure": dict(Counter(i["structure"] for i in items)),
            "source_versions": dict(Counter(i["source_version"] for i in items)),
            "semantic_approvals": 0,
            "approved_moments": 0,
        },
        "items": items,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("sha256-report", "duration-report", "output"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--release", required=True)
    parser.add_argument("--release-audio-inventory", type=Path)
    parser.add_argument("--release-transcript-manifest", type=Path)
    args = parser.parse_args()
    if args.output.name == "shared_audio_provenance.json":
        parser.error("Use a separate report path, not the runtime manifest name")
    try:
        report = reconcile(
            args.sha256_report.read_bytes(),
            args.duration_report.read_bytes(),
            release=args.release,
            inventory_raw=AUDIO_INVENTORY.read_bytes(),
            transcript_root=TRANSCRIPTS,
            release_inventory_raw=(
                args.release_audio_inventory.read_bytes() if args.release_audio_inventory else None
            ),
            release_transcripts_raw=(
                args.release_transcript_manifest.read_bytes()
                if args.release_transcript_manifest
                else None
            ),
        )
        write_manifest(args.output, report)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Reconciliation failed: {exc}\n")
    print(json.dumps(report["coverage"], sort_keys=True))


if __name__ == "__main__":
    main()
