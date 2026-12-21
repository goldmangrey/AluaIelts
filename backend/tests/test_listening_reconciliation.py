import copy
import json
from pathlib import Path

import pytest

from app.modules.listening import reconcile_provenance as tool


def encode(value):
    return json.dumps(value).encode()


@pytest.fixture
def local_inputs():
    raw = tool.AUDIO_INVENTORY.read_bytes()
    inventory = tool.index_inventory(raw)
    checksums = "".join(f"{'a' * 64}  {tool.ORACLE_ROOT}{p}\n" for p in inventory)
    files = [
        {
            "exam_id": a["exam_id"],
            "part_number": a["part_number"],
            "relative_path": p,
            "duration_seconds": 3600.125,
        }
        for p, a in inventory.items()
    ]
    return (
        raw,
        inventory,
        checksums,
        {"verified_count": len(files), "error_count": 0, "files": files, "errors": []},
    )


# Hashes from the immutable Oracle release manifest before the Stage 4.4 repair.
TAIL_REPAIRS = {
    "cambridge-06-test-03-part-02": (
        403.652,
        "24.808",
        73,
        b',{"id":"seg-0074","start":398.48,"end":428.46,"text":"Thank you."}',
        "e642008e15540bd6a6984c3b88af59293507d04c819c3508968a7ca235fce297",
    ),
    "cambridge-08-test-01-part-02": (
        361.665,
        "24.775",
        48,
        b',{"id":"seg-0049","start":356.46,"end":386.44,"text":"Thank you."}',
        "5979d42cc6f9403ff413affb08434b2788fcba0cf5f17f06aef8f640f4252c77",
    ),
    "cambridge-11-test-01-part-01": (
        577.889,
        "0.111",
        86,
        b',{"id":"seg-0087","start":576.0,"end":578.0,"text":"You"}',
        "c95e5baf400453247e39e88ad68b698ce20bc26d20a9d3a4f2b8779303d5d947",
    ),
}


@pytest.fixture
def original_transcripts(tmp_path):
    manifest = (tool.TRANSCRIPTS / "manifest.json").read_bytes()
    items = json.loads(manifest)["items"]
    assert len(items) == 288
    assert {p.name for p in tool.TRANSCRIPTS.glob("*.json")} == {
        "manifest.json",
        *(item["file"] for item in items),
    }
    for item in items:
        path = tool.TRANSCRIPTS / item["file"]
        raw = path.read_bytes()
        assert tool.sha256(raw) == item["sha256"]
        repair = TAIL_REPAIRS.get(path.stem)
        if repair is None:
            (tmp_path / path.name).symlink_to(path)
            continue
        _, _, earlier_count, tail, original_hash = repair
        doc = json.loads(raw)
        assert doc["audio_verified"] is False
        assert len(doc["segments"]) == earlier_count
        assert doc["segments"][-1]["id"] == f"seg-{earlier_count:04}"
        removed = json.loads(tail[1:])
        assert all(seg["id"] != removed["id"] for seg in doc["segments"])
        boundary = b'],"complete":'
        assert raw.count(boundary) == 1
        original = raw.replace(boundary, tail + boundary)
        # Restoring only the deleted bytes must reproduce the exact pre-repair digest,
        # including every earlier segment and all metadata.
        assert tool.sha256(original) == original_hash
        (tmp_path / path.name).write_bytes(original)
        manifest = manifest.replace(item["sha256"].encode(), original_hash.encode(), 1)
    assert tool.sha256(manifest) == (
        "ba3b10810df39adec3edd16b0227ee1c21a5c187a98196c048e9e1bafce04ff4"
    )
    (tmp_path / "manifest.json").write_bytes(manifest)
    return tmp_path, manifest


def test_operator_schema_full_inventory_and_tail_repairs(local_inputs, original_transcripts):
    raw, _, checksums, durations = local_inputs
    original_root, original_manifest = original_transcripts
    for item in durations["files"]:
        aid = f"{item['exam_id']}-part-{item['part_number']:02}"
        if aid in TAIL_REPAIRS:
            item["duration_seconds"] = TAIL_REPAIRS[aid][0]
    kwargs = dict(
        release="fixture",
        inventory_raw=raw,
        release_inventory_raw=raw,
        release_transcripts_raw=original_manifest,
    )
    original = tool.reconcile(
        checksums.encode(), encode(durations), transcript_root=original_root, **kwargs
    )
    assert original["coverage"]["structure"] == {"passed": 285, "quarantined": 3}
    for item in original["items"]:
        if item["audio_id"] in TAIL_REPAIRS:
            _, overrun, _, tail, _ = TAIL_REPAIRS[item["audio_id"]]
            (diagnostic,) = item["overruns"]
            assert diagnostic["segment"] == json.loads(tail[1:])
            assert diagnostic["overrun_seconds"] == overrun
            assert diagnostic["final_spoken_phrase_verified"] is False

    result = tool.reconcile(
        checksums.encode(), encode(durations), transcript_root=tool.TRANSCRIPTS, **kwargs
    )
    reordered = {**durations, "files": durations["files"][::-1]}
    other = tool.reconcile(
        checksums.encode(), encode(reordered), transcript_root=tool.TRANSCRIPTS, **kwargs
    )
    assert result["items"] == other["items"]
    assert result["coverage"]["operator_audio_measurements"] == 288
    assert result["coverage"]["local_transcript_digests_matched"] == 288
    assert result["coverage"]["structure"] == {"passed": 288}
    assert result["coverage"]["source_versions"] == {"matched": 285, "incompatible": 3}
    assert {i["audio_id"] for i in result["items"] if i["source_version"] == "incompatible"} == set(
        TAIL_REPAIRS
    )
    for item in result["items"]:
        assert item["release_inventory_match"] is True
        assert item["runtime_eligible"] is False
        assert item["alignment"] == {"verified": False} and not item["moments"]
        assert not item.get("overruns")


@pytest.mark.parametrize("fault", ["hash", "duplicate", "missing", "extra", "traversal", "root"])
def test_checksum_rejects_ambiguous_reports(local_inputs, fault):
    _, inventory, checksums, _ = local_inputs
    lines = checksums.splitlines()
    if fault == "hash":
        lines[0] = "z" + lines[0][1:]
    elif fault == "duplicate":
        lines.append(lines[0])
    elif fault == "missing":
        lines.pop()
    elif fault == "extra":
        lines[0] = f"{'a' * 64}  {tool.ORACLE_ROOT}unexpected.mp3"
    elif fault == "traversal":
        lines[0] = lines[0].replace(tool.ORACLE_ROOT, tool.ORACLE_ROOT + "../audio/")
    else:
        lines[0] = lines[0].replace(tool.ORACLE_ROOT, "/other/")
    stats = tool.parse_checksums("\n".join(lines).encode(), inventory).stats(inventory)
    assert stats["invalid_records"] == (fault != "missing")
    assert stats["missing_identities"] == (fault != "duplicate")
    assert stats["duplicate_records"] == (fault == "duplicate")


@pytest.mark.parametrize(
    "fault", ["duplicate", "identity", "missing", "extra", "negative", "precision"]
)
def test_durations_reject_inconsistent_records(local_inputs, fault):
    _, inventory, _, durations = local_inputs
    first = durations["files"][0]
    if fault == "duplicate":
        second = durations["files"][1]
        first.update(exam_id=second["exam_id"], part_number=second["part_number"])
    elif fault == "identity":
        first["exam_id"] = "unknown-exam"
    elif fault == "missing":
        del first["duration_seconds"]
    elif fault == "extra":
        first["relative_path"] = "not-in-catalog.mp3"
    else:
        first["duration_seconds"] = -1 if fault == "negative" else 3600.1234
    stats = tool.parse_durations(encode(durations), inventory).stats(inventory)
    assert stats["invalid_records"] == (2 if fault == "duplicate" else 1)
    assert stats["missing_identities"] == (2 if fault == "duplicate" else 1)
    assert stats["duplicate_records"] == (fault == "duplicate")


@pytest.mark.parametrize("raw", [b"{", b'{"x": NaN}', b'{"x": 1, "x": 2}'])
def test_strict_json(raw):
    with pytest.raises(ValueError):
        tool.strict_json(raw)


def test_release_digest_comparison_and_local_digest_mismatch(local_inputs, tmp_path):
    raw, _, checksums, durations = local_inputs
    manifest_path = tool.TRANSCRIPTS / "manifest.json"
    release = json.loads(manifest_path.read_bytes())
    altered = copy.deepcopy(release)
    altered["items"][0]["sha256"] = "0" * 64
    changed = altered["items"][0]["file"]
    (tmp_path / "manifest.json").write_bytes(encode(altered))
    for item in release["items"]:
        name = item["file"]
        (tmp_path / name).symlink_to(tool.TRANSCRIPTS / name)
    result = tool.reconcile(
        checksums.encode(),
        encode(durations),
        release="fixture",
        inventory_raw=raw,
        transcript_root=tmp_path,
        release_inventory_raw=raw,
        release_transcripts_raw=encode(release),
    )
    assert result["coverage"]["source_versions"] == {"matched": 287, "incompatible": 1}
    item = next(i for i in result["items"] if i["transcript_file"] == changed)
    assert item["structure"] == "quarantined"
    assert item["source_version"] == "incompatible"
    assert item["reason"] == "Local transcript digest differs from manifest"


def test_import_is_rejected_by_runtime(test_media_report):
    from app.modules.listening.provenance import binding_for, write_manifest

    report, inv, audio, root, output = test_media_report
    write_manifest(output, report)
    with pytest.raises(ValueError, match="Missing/ambiguous provenance"):
        binding_for(inv, audio["exam_id"], audio["part_number"], audio, output, root)


@pytest.fixture
def test_media_report(tmp_path):
    # Real, tiny WAV bytes to verify the measurement import, separate from the Oracle files.
    import wave

    from app.modules.listening.provenance import sha256_file

    path = tmp_path / "example.wav"
    with wave.open(str(path), "wb") as media:
        media.setparams((1, 1, 8000, 0, "NONE", "not compressed"))
        media.writeframes(b"\x80" * 8000)
    hashed, stat = sha256_file(path)
    audio = {
        "exam_id": "test-audio",
        "part_number": 1,
        "audio_id": "test-audio-part-01",
        "relative_path": path.name,
        "book": 4,
        "printed_test_number": 1,
        "byte_size": stat[2],
        "sha256": hashed,
    }
    transcript = encode(
        {
            "book": 4,
            "test": 1,
            "section": 1,
            "source_audio": path.name,
            "complete": True,
            "segments": [{"id": "s1", "start": 0, "end": 1, "text": "Fixture"}],
        }
    )
    name = audio["audio_id"] + ".json"
    (tmp_path / name).write_bytes(transcript)
    (tmp_path / "manifest.json").write_bytes(
        encode({"version": 1, "items": [{"file": name, "sha256": tool.sha256(transcript)}]})
    )
    inventory = encode({"version": 1, "items": [audio]})
    checksum = f"{hashed}  {tool.ORACLE_ROOT}{path.name}\n".encode()
    duration = encode(
        {
            "verified_count": 1,
            "error_count": 0,
            "errors": [],
            "files": [
                {
                    "exam_id": "test-audio",
                    "part_number": 1,
                    "relative_path": path.name,
                    "duration_seconds": 1,
                }
            ],
        }
    )
    report = tool.reconcile(
        checksum,
        duration,
        release="fixture",
        inventory_raw=inventory,
        transcript_root=tmp_path,
        expected_count=1,
    )
    assert report["items"][0]["audio_sha256"] == hashed
    path.write_bytes(path.read_bytes() + b"changed")
    changed, _ = sha256_file(path)
    assert changed != hashed
    assert tool.parse_checksums(
        f"{changed}  {tool.ORACLE_ROOT}{path.name}\n".encode(), tool.index_inventory(inventory)
    ).errors
    return report, None, audio, tmp_path, Path(tmp_path / "report.json")
