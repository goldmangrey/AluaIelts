# ruff: noqa: F811
"""Local audio fixtures only. No approvals for real Cambridge content are manufactured."""

import copy
import json
from types import SimpleNamespace

import pytest
from test_household_bootstrap import bootstrap, headers, postgres_url, system  # noqa: F401
from test_listening import listening  # noqa: F401
from test_shared_adapters import (  # noqa: F401
    block_external,
    completed_listening,
    listening_fixture,
)

from app.modules.listening import ai_review
from app.modules.listening import provenance as p
from app.modules.practice import shared_adapters as adapters


def fixture(listening, monkeypatch, tmp_path):
    service, client = listening_fixture(listening, monkeypatch, tmp_path)
    eid = "cambridge-04-test-01"
    catalog = SimpleNamespace(
        audio={eid: {1: service.catalog.audio[eid][1]}},
        exams=service.catalog.exams,
        keys=service.catalog.keys,
        audio_path=service.catalog.audio_path,
    )
    return service, client, catalog, eid


def test_offline_integrity_does_not_imply_alignment(listening, monkeypatch, tmp_path):
    _, _, catalog, _ = fixture(listening, monkeypatch, tmp_path)
    manifest = p.build_manifest(catalog, ai_review.TRANSCRIPTS)
    assert manifest == p.build_manifest(catalog, ai_review.TRANSCRIPTS)
    assert manifest["coverage"] == {
        "verified_files": 1,
        "aligned_parts": 0,
        "verified_questions": 0,
    }
    adapters.AUDIO_PROVENANCE.write_text(json.dumps(manifest))
    item = manifest["items"][0]
    with pytest.raises(ValueError, match="alignment"):
        p.binding_for(
            catalog,
            item["exam_identity"],
            1,
            catalog.audio[item["exam_identity"]][1],
            adapters.AUDIO_PROVENANCE,
            ai_review.TRANSCRIPTS,
        )
    assert (
        item["audio_sha256"]
        == p.sha256_file(catalog.audio_path(catalog.audio[item["exam_identity"]][1]))[0]
    )


def approved_manifest(catalog, eid):
    manifest = p.build_manifest(catalog, ai_review.TRANSCRIPTS)
    item = manifest["items"][0]
    qid = eid + "-q01"
    approval = {
        **item,
        "alignment": {
            "verified": True,
            "method": "human_audio_review",
            "evidence_ref": "synthetic-fixture-review",
        },
        "moments": [
            {
                "question_identity": qid,
                "question_digest": p.question_digest(catalog.exams[eid], catalog.keys[eid], qid),
                "verified": True,
                "method": "human_audio_review",
                "evidence_ref": "synthetic-question-review",
                "segment_ids": ["s1"],
            }
        ],
    }
    return p.build_manifest(catalog, ai_review.TRANSCRIPTS, {"items": [approval]})


def test_correct_moment_no_inference_and_version_binding(listening, monkeypatch, tmp_path):
    service, client, catalog, eid = fixture(listening, monkeypatch, tmp_path)
    manifest = approved_manifest(catalog, eid)
    adapters.AUDIO_PROVENANCE.write_text(json.dumps(manifest))
    monkeypatch.setattr(p, "PROVENANCE", adapters.AUDIO_PROVENANCE)
    monkeypatch.setattr(p, "TRANSCRIPTS", ai_review.TRANSCRIPTS)
    user, h, base, aid = completed_listening(client, "husband", "shopping")
    response = client.get(base + "/moments/1", headers=h)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    moment = response.json()["moment"]
    assert (moment["start"], moment["end"], moment["part"]) == (1, 5, 1)
    assert client.post(base + "/ai-review/1", headers=h).status_code == 422
    assert client.get(base + "/moments/1").status_code == 401
    # Stale frozen question, missing approvals and changed bytes all fail closed.
    for mutation in ["question", "missing", "audio", "transcript"]:
        altered = copy.deepcopy(manifest)
        if mutation == "question":
            altered["items"][0]["moments"][0]["question_digest"] = "0" * 64
        elif mutation == "missing":
            altered["items"][0]["moments"] = []
        elif mutation == "audio":
            altered["items"][0]["file_signature"][2] += 1
        else:
            altered["items"][0]["transcript_sha256"] = "0" * 64
        adapters.AUDIO_PROVENANCE.write_text(json.dumps(altered))
        assert client.get(base + "/moments/1", headers=h).json() == {"moment": None}
    from app.modules.practice.review_orchestrator import PersonalReviews, ReviewRequest

    personal = PersonalReviews(service.db)
    context, _ = personal.load(ReviewRequest("listening", user["profile"]["uid"], aid, "1"))
    historical = {
        "what_happened": "Сохранённый разбор",
        "why": "История",
        "next_time": "Совет",
        "evidence": {
            "available": True,
            "part": 1,
            "clip_start": 1,
            "clip_end": 5,
            "segment_ids": ["s1"],
            "quote": "test",
        },
    }
    saved = personal.save(context, historical, "historical-test")
    replay = client.post(base + "/ai-review/1", headers=h).json()
    assert replay["saved_review_id"] == saved["saved_review_id"]
    assert replay["what_happened"] == historical["what_happened"]
    other, _ = bootstrap(client, "wife")
    assert client.get(base + "/moments/1", headers=headers(other)).status_code == 404
    from uuid import uuid4

    active = client.post(
        "/api/v1/listening/attempts", headers=h, json={"event_id": str(uuid4()), "exam_id": eid}
    ).json()
    assert (
        client.get(f"/api/v1/listening/attempts/{active['id']}/moments/1", headers=h).status_code
        == 409
    )
    assert service.db.engine.pool.checkedout() == 0


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1, 13, True])
def test_bad_timestamps_rejected(bad):
    doc = {"complete": True, "segments": [{"id": "s1", "start": 1, "end": bad, "text": "fixture"}]}
    with pytest.raises(ValueError):
        p.validate_segments(doc, 12)


@pytest.mark.parametrize("change", ["segment", "duplicate", "unreviewed", "question", "hash"])
def test_bad_approvals_rejected(listening, monkeypatch, tmp_path, change):
    _, _, catalog, eid = fixture(listening, monkeypatch, tmp_path)
    item = approved_manifest(catalog, eid)["items"][0]
    if change == "segment":
        item["moments"][0]["segment_ids"] = ["missing"]
    elif change == "duplicate":
        item["moments"] *= 2
    elif change == "unreviewed":
        item["alignment"] = {"verified": False}
    elif change == "question":
        item["moments"][0]["question_digest"] = "0" * 64
    else:
        item["audio_sha256"] = "0" * 64
    with pytest.raises((ValueError, StopIteration)):
        p.build_manifest(catalog, ai_review.TRANSCRIPTS, {"items": [item]})


@pytest.mark.parametrize("fault", ["container", "digest", "duplicate-segment", "wrong-transcript"])
def test_offline_manifest_rejects_integrity_errors(listening, monkeypatch, tmp_path, fault):
    from hashlib import sha256

    _, _, catalog, eid = fixture(listening, monkeypatch, tmp_path)
    audio = catalog.audio[eid][1]
    root = ai_review.TRANSCRIPTS
    doc_path = root / "cambridge-04-test-01-part-01.json"
    manifest_path = root / "manifest.json"
    if fault == "container":
        audio["mime_type"] = "audio/mp4"
    elif fault == "digest":
        audio["sha256"] = "0" * 64
    else:
        parsed = json.loads(doc_path.read_bytes())
        parsed["segments"].append(parsed["segments"][0])
        doc_path.write_text(json.dumps(parsed))
        if fault == "duplicate-segment":
            manifest = json.loads(manifest_path.read_bytes())
            manifest["items"][0]["sha256"] = sha256(doc_path.read_bytes()).hexdigest()
            manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        p.build_manifest(catalog, root)


def test_atomic_manifest_preserves_existing_output(tmp_path):
    output = tmp_path / "manifest.json"
    p.write_manifest(output, {"version": 2})
    original = output.read_bytes()
    with pytest.raises(FileExistsError):
        p.write_manifest(output, {"version": 999})
    assert output.read_bytes() == original
    assert list(tmp_path.iterdir()) == [output]
