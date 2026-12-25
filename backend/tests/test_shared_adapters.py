"""Actual adapter/validator paths with frozen local IELTS content, no live inference."""

# ruff: noqa: F811
import copy
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from threading import local
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from test_household_bootstrap import bootstrap, headers, postgres_url, system  # noqa: F401
from test_listening import listening  # noqa: F401
from test_reading import start
from test_reading_ai import model_for, submit_payload
from test_shared_reviews import allow_retry, database, identity  # noqa: F401

from app.core.config import get_settings
from app.core.exceptions import AluaError
from app.modules.listening import ai_review as la
from app.modules.listening.provenance import file_signature, sha256_file
from app.modules.practice import shared_adapters as adapters
from app.modules.practice.review_orchestrator import PersonalReviews, ReviewRequest
from app.modules.practice.shared_review_models import SharedAIReviewJobRow as Job
from app.modules.practice.shared_review_models import SharedAIReviewRow as Review
from app.modules.practice.shared_reviews import SharedReviewRepository, build_key


@pytest.fixture(autouse=True)
def block_external(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Unexpected external inference: test must inject provider")

    monkeypatch.setattr(la.httpx, "post", blocked)
    monkeypatch.setattr(la.httpx, "stream", blocked)


def enable(monkeypatch):
    for name, value in [
        ("shared_ai_review_enabled", True),
        ("shared_ai_review_write_enabled", True),
        ("shared_ai_review_canary_percent", 100),
    ]:
        monkeypatch.setattr(get_settings(), name, value)


@pytest.mark.parametrize(
    "number,answer", [(1, "TRUE"), (1, "FALSE"), (1, ""), (14, "A"), (14, "B"), (14, "D"), (14, "")]
)
def test_reading_real_frozen_shared_two_learners(system, monkeypatch, number, answer):
    db, client, _ = system
    enable(monkeypatch)
    calls = []
    connections = local()

    def checkout(*_):
        connections.count = getattr(connections, "count", 0) + 1

    def checkin(*_):
        connections.count -= 1

    async def inference(module, context, authorization):
        assert getattr(connections, "count", 0) == 0
        calls.append(context["question_id"])
        return model_for(context)

    monkeypatch.setattr(adapters, "infer", inference)
    requests = []
    for alias in ["husband", "wife"]:
        user, _ = bootstrap(client, alias)
        h = headers(user)
        attempt, _ = start(client, h, eid="cambridge-04-test-01")
        # First passage has deterministic boolean questions 1-7.
        qid = f"cambridge-04-test-01-q-{number:02}"
        base = f"/api/v1/reading/attempts/{attempt['id']}"
        assert (
            client.post(
                base + "/submit", headers=h, json=submit_payload(attempt, {qid: answer})
            ).status_code
            == 200
        )
        requests.append((base + f"/ai-review/{qid}", h))
    event.listen(db.engine, "checkout", checkout)
    event.listen(db.engine, "checkin", checkin)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda item: client.post(item[0], headers=item[1]), requests))
    finally:
        event.remove(db.engine, "checkout", checkout)
        event.remove(db.engine, "checkin", checkin)
    if responses[0].json().get("review", {}).get("reason") == "correct_answer_no_ai":
        assert calls == []
        assert all(r.json()["review"]["reason"] == "correct_answer_no_ai" for r in responses)
        with db.session() as session:
            assert session.scalar(select(Review)) is None
        return
    for response in responses:
        assert response.status_code == 200, response.text
        assert response.json()["review"]["evidence_status"] == "found"
    assert len(calls) == 1
    with db.session() as s:
        row = s.scalar(select(Review))
        assert row.quality_status == "source_validated"
        assert "learner_id" not in row.key_document


def listening_fixture(listening, monkeypatch, tmp_path, part=1):
    service, client, _, _ = listening
    enable(monkeypatch)
    root = tmp_path / "transcripts"
    root.mkdir()
    # Use the real adapter and manifest format with local test media; never label test
    # audio as authentic Cambridge. Production provenance extraction uses catalog assets.
    doc = copy.deepcopy(la.transcript(4, 1, part))
    doc["complete"] = True
    doc["source_audio"] = "fixture.mp3"
    doc["segments"] = [
        {
            "id": "s1",
            "start": 1,
            "end": 5,
            "text": "The answer is shopping and the postcode is BS8.",
        }
    ]
    name = f"cambridge-04-test-01-part-{part:02}.json"
    data = json.dumps(doc).encode()
    (root / name).write_bytes(data)
    (root / "manifest.json").write_text(
        json.dumps({"items": [{"file": name, "sha256": hashlib.sha256(data).hexdigest()}]})
    )
    audio = service.catalog.audio["cambridge-04-test-01"][part]
    binding = root / "audio-provenance.json"
    binding.write_text(
        json.dumps(
            {
                "version": 2,
                "items": [
                    {
                        "exam_identity": "cambridge-04-test-01",
                        "part": part,
                        "relative_path": audio["relative_path"],
                        "audio_sha256": sha256_file(service.catalog.audio_path(audio))[0],
                        "transcript_sha256": hashlib.sha256(data).hexdigest(),
                        "transcript_file": name,
                        "file_signature": file_signature(service.catalog.audio_path(audio)),
                        "file_integrity_verified": True,
                        "duration": 12,
                        "alignment": {
                            "verified": True,
                            "method": "human_audio_review",
                            "evidence_ref": "synthetic-test-only",
                        },
                        "moments": [],
                    }
                ],
            }
        )
    )
    monkeypatch.setattr(adapters, "AUDIO_PROVENANCE", binding)
    monkeypatch.setattr(la, "TRANSCRIPTS", root)
    la.transcript.cache_clear()
    return service, client


def completed_listening(client, alias, answer, number=1):
    user, _ = bootstrap(client, alias)
    h = headers(user)
    created = client.post(
        "/api/v1/listening/attempts",
        headers=h,
        json={"event_id": str(uuid4()), "exam_id": "cambridge-04-test-01"},
    ).json()
    base = f"/api/v1/listening/attempts/{created['id']}"
    r = client.post(
        base + "/sync",
        headers=h,
        json={
            "event_id": str(uuid4()),
            "expected_version": 0,
            "answers": {f"cambridge-04-test-01-q{number:02}": answer},
            "state": created["state"],
        },
    )
    assert r.status_code == 200
    assert (
        client.post(
            base + "/submit", headers=h, json={"event_id": str(uuid4()), "expected_version": 1}
        ).status_code
        == 200
    )
    return user, h, base, created["id"]


@pytest.mark.parametrize("answer", ["shopping", ""])
def test_listening_real_adapter_correct_unanswered(listening, monkeypatch, tmp_path, answer):
    service, client = listening_fixture(listening, monkeypatch, tmp_path)
    calls = []

    async def inference(module, context, authorization):
        assert service.db.engine.pool.checkedout() == 0
        calls.append(1)
        return {
            "what_happened": "Ответ подтверждается цитатой.",
            "why": "Сравните ключ с подтверждением в записи.",
            "next_time": "Проверьте написание ответа.",
            "segment_ids": ["s1"],
            "quote": "The answer is shopping",
        }

    monkeypatch.setattr(adapters, "infer", inference)
    for alias in ["husband", "wife"]:
        user, h, base, aid = completed_listening(client, alias, answer)
        attempt, _ = PersonalReviews(service.db).load(
            ReviewRequest("listening", user["profile"]["uid"], aid, "1")
        )
        if answer == "shopping":
            result = client.post(base + "/ai-review/1", headers=h)
            assert result.status_code == 422
            assert calls == []
            continue
        ctx = la.AIReview(service).context(user["profile"]["uid"], aid, 1)
        assert adapters.source_key("listening", attempt, ctx, service) is not None, ctx
        result = client.post(base + "/ai-review/1", headers=h)
        assert result.status_code == 200, result.text
        assert result.json()["evidence"]["available"]
        assert result.json()["evidence"]["clip_start"] == 0
    assert calls == ([] if answer == "shopping" else [1])
    la.transcript.cache_clear()


def test_provenance_changes_and_exclusions(listening, monkeypatch, tmp_path):
    service, client = listening_fixture(listening, monkeypatch, tmp_path)
    user, h, base, aid = completed_listening(client, "husband", "")
    uid = user["profile"]["uid"]
    attempt, _ = PersonalReviews(service.db).load(ReviewRequest("listening", uid, aid, "1"))
    context = la.AIReview(service).context(uid, aid, 1)
    key = adapters.source_key("listening", attempt, context, service)
    assert key is not None
    bad = copy.deepcopy(context)
    bad["segments"][0]["text"] += " changed"
    assert adapters.source_key("listening", attempt, bad, service) is None
    bad = context | {"question_type": "multiple_choice_multiple"}
    assert adapters.source_key("listening", attempt, bad, service) is None
    media = service.catalog.audio_path(attempt.snapshot["audio"]["1"])
    data = bytearray(media.read_bytes())
    data[-1] ^= 1
    media.write_bytes(data)
    with pytest.raises(ValueError):
        adapters.source_key("listening", attempt, context, service)
    media.unlink()
    with pytest.raises((OSError, AluaError)):
        adapters.source_key("listening", attempt, context, service)
    la.transcript.cache_clear()


def test_transient_recovery_preserves_lifetime_fence(database):
    db, _, _ = database
    repo = SharedReviewRepository(db)
    key = build_key(identity())
    for n in range(1, 7):
        claim = repo.claim(key)
        assert claim.status == "claimed" and claim.lease.fence == n
        assert repo.fail_transient(claim.lease, retry_after=60)
        assert repo.claim(key).status == "retry_later"
        with db.session() as s:
            job = s.get(Job, key.cache_key)
            assert (job.next_retry_at - job.updated_at).total_seconds() >= 60
            assert job.attempt_count == n
        allow_retry(db, key)
    owner = repo.claim(key)
    assert owner.status == "claimed"
    assert not repo.fail_transient(claim.lease)
    repo.fail(owner.lease, "invalid_evidence")
    assert repo.claim(key).status == "exhausted"


def test_disabled_no_dispatch(system, monkeypatch):
    db, client, _ = system
    assert not get_settings().shared_ai_review_enabled
    monkeypatch.setattr(adapters, "dispatch", lambda *args: pytest.fail("disabled dispatcher"))
    # An unauthorized request must remain rejected without touching the coordinator.
    assert client.post(f"/api/v1/reading/attempts/{uuid4()}/ai-review/q").status_code == 401


@pytest.mark.parametrize("answer", ["A", "B", "C", ""])
def test_listening_single_choice_real_context_keys(listening, monkeypatch, tmp_path, answer):
    service, client = listening_fixture(listening, monkeypatch, tmp_path, part=3)
    calls = []

    async def inference(module, context, authorization):
        assert service.db.engine.pool.checkedout() == 0
        calls.append(1)
        return {
            "what_happened": "Сравните ответ с записью.",
            "why": "Используйте подтверждённый фрагмент записи.",
            "next_time": "Сопоставьте вопрос и цитату.",
            "segment_ids": ["s1"],
            "quote": context["segments"][0]["text"],
        }

    monkeypatch.setattr(adapters, "infer", inference)
    keys = []
    for alias in ["husband", "wife"]:
        user, h, base, aid = completed_listening(client, alias, answer, number=21)
        uid = user["profile"]["uid"]
        attempt, _ = PersonalReviews(service.db).load(ReviewRequest("listening", uid, aid, "21"))
        verdict = next(q for q in attempt.result["questions"] if q["question_number"] == 21)
        if verdict["correct"]:
            assert client.post(base + "/ai-review/21", headers=h).status_code == 422
            assert calls == []
            continue
        context = la.AIReview(service).context(uid, aid, 21)
        key = adapters.source_key("listening", attempt, context, service)
        assert key is not None
        keys.append(key)
        response = client.post(base + "/ai-review/21", headers=h)
        assert response.status_code == 200, response.text
        assert response.json()["evidence"]["available"]
        if not context.get("category") == "CORRECT" and answer:
            other = copy.deepcopy(attempt)
            saved = next(r for r in other.result["questions"] if r["question_number"] == 21)
            saved["user_answer"] = "D" if answer != "D" else "B"
            assert adapters.source_key("listening", other, context, service) != key
    if keys:
        assert keys[0] == keys[1]
        assert calls == [1]
    else:
        assert calls == []
    la.transcript.cache_clear()


def test_real_contract_does_not_accept_synthetic_assertions(database):
    from test_shared_reviews import artifact

    from app.modules.practice.shared_reviews import TrustedValidatedReview, build_trusted_key

    db, cfg, _ = database
    doc = identity()
    doc["source_provenance"]["kind"] = "listening_verified_v1"
    key = build_trusted_key(doc)
    repo = SharedReviewRepository(db)
    lease = repo.claim(key).lease
    with pytest.raises(ValueError):
        repo.publish(key, lease, artifact())
    valid = TrustedValidatedReview.model_validate(
        artifact().model_dump() | {"validation_scope": "listening_verified_v1"}
    )
    assert repo.publish(key, lease, valid)
    repo.invalidate(key)
    assert repo.lookup(key) is None
    # Downgrade refuses to discard real historical rows.
    from sqlalchemy.exc import IntegrityError

    from alembic import command

    with pytest.raises(IntegrityError):
        command.downgrade(cfg, "20261117_0012")
    with db.session() as session:
        assert session.scalar(select(Review)).raw_review == valid.raw_review


def test_real_crashed_owner_recovers_with_backoff(database):
    from test_shared_reviews import expire

    from app.modules.practice.shared_reviews import build_trusted_key

    db, _, _ = database
    doc = identity()
    doc["source_provenance"]["kind"] = "listening_verified_v1"
    key = build_trusted_key(doc)
    repo = SharedReviewRepository(db)
    for n in range(5):
        claim = repo.claim(key)
        assert claim.status == "claimed"
        expire(db, key)
        assert repo.claim(key).status == "retry_later"
        allow_retry(db, key)
    assert repo.claim(key).status == "claimed"


def test_missing_audio_binding_is_personal_only(listening, monkeypatch, tmp_path):
    service, client = listening_fixture(listening, monkeypatch, tmp_path)
    user, _, _, aid = completed_listening(client, "husband", "")
    uid = user["profile"]["uid"]
    attempt, _ = PersonalReviews(service.db).load(ReviewRequest("listening", uid, aid, "1"))
    ctx = la.AIReview(service).context(uid, aid, 1)
    adapters.AUDIO_PROVENANCE.write_text('{"version":1,"items":[]}')
    with pytest.raises(ValueError):
        adapters.source_key("listening", attempt, ctx, service)
    la.transcript.cache_clear()


@pytest.mark.parametrize("failure", ["evidence", "requester_quota"])
def test_reading_changed_frozen_source_and_invalid_evidence(system, monkeypatch, failure):
    from app.modules.reading import ai_review as reading
    from app.modules.reading.router import get_reading_service

    db, client, _ = system
    enable(monkeypatch)
    owner, _ = bootstrap(client, "husband")
    h = headers(owner)
    row, _ = start(client, h, eid="cambridge-04-test-01")
    qid = "cambridge-04-test-01-q-14"
    base = f"/api/v1/reading/attempts/{row['id']}"
    client.post(base + "/submit", headers=h, json=submit_payload(row, {qid: "A"}))
    uid = owner["profile"]["uid"]
    attempt, _ = PersonalReviews(db).load(ReviewRequest("reading", uid, row["id"], qid))
    service = get_reading_service()
    context = reading.ReadingAIReview(service).context(uid, row["id"], qid)
    original = adapters.source_key("reading", attempt, context, service)
    changed = copy.deepcopy(context)
    changed["blocks"][0]["text"] += " Changed source."
    assert adapters.source_key("reading", attempt, changed, service) != original
    assert (
        adapters.source_key(
            "reading", attempt, context | {"question_type": "matching_headings"}, service
        )
        is None
    )

    async def invalid(*args):
        return {"evidence_status": "found", "evidence": [{"candidate_id": "invented"}]}

    monkeypatch.setattr(adapters, "infer", invalid)
    if failure == "requester_quota":

        def limited(uid):
            raise AluaError("Rate limited", "rate_limited", 429)

        monkeypatch.setattr(reading, "allowance", limited)
    response = client.post(base + f"/ai-review/{qid}", headers=h)
    assert response.status_code == 503
    with db.session() as s:
        assert s.scalar(select(Review)) is None
        assert s.scalar(select(Job)).status == "retryable_failed"
        if failure == "requester_quota":
            assert s.scalar(select(Job)).last_error_code == "transient_provider"


def test_disabled_actual_review_never_queries_shared(system, monkeypatch, tmp_path):
    from sqlalchemy import event
    from test_reading_ai import fake_stream

    from app.modules.reading import ai_review as reading

    db, client, _ = system
    owner, _ = bootstrap(client, "husband")
    h = headers(owner)
    row, _ = start(client, h, eid="cambridge-04-test-01")
    qid = "cambridge-04-test-01-q-01"
    base = f"/api/v1/reading/attempts/{row['id']}"
    client.post(base + "/submit", headers=h, json=submit_payload(row, {qid: ""}))
    context = client.get(base + f"/ai-review/{qid}/context", headers=h).json()
    monkeypatch.setattr(get_settings(), "reading_ai_cache_root", str(tmp_path / "private"))
    monkeypatch.setattr(
        reading.httpx,
        "stream",
        lambda *a, **kw: fake_stream(context, model_for(context), [], *a, **kw),
    )
    monkeypatch.setattr(adapters, "dispatch", lambda *a: pytest.fail("disabled dispatcher"))
    queries = []

    def capture(connection, cursor, statement, parameters, ctx, many):
        queries.append(statement)

    event.listen(db.engine, "before_cursor_execute", capture)
    try:
        response = client.post(base + f"/ai-review/{qid}", headers=h)
        assert response.status_code == 200, response.text
        assert not any("shared_ai_review" in q for q in queries)
    finally:
        event.remove(db.engine, "before_cursor_execute", capture)


def test_trusted_path_deadline_and_synthetic_rejection(database):
    import asyncio
    import time
    from dataclasses import replace

    from test_review_orchestrator import seed, setup

    from app.core.exceptions import ExternalServiceError
    from app.modules.practice.review_orchestrator import TrustedAdapter
    from app.modules.practice.shared_reviews import build_trusted_key

    db, _, _ = database
    request = seed(db)
    service, adapter, _, key = setup(db)
    trusted = TrustedAdapter(
        adapter.eligible_key,
        adapter.generate,
        adapter.validate,
        adapter.revalidate,
        adapter.assemble,
    )
    with pytest.raises(ExternalServiceError):
        asyncio.run(service.review(request, trusted, write_enabled=True))
    doc = identity()
    doc["source_provenance"]["kind"] = "listening_verified_v1"
    real_key = build_trusted_key(doc)
    closed = []

    async def slow(_):
        assert db.engine.pool.checkedout() == 0
        try:
            await asyncio.Event().wait()
        finally:
            closed.append(True)

    trusted = replace(trusted, eligible_key=lambda _: real_key, generate=slow)
    with pytest.raises(ExternalServiceError):
        asyncio.run(
            service.review(request, trusted, write_enabled=True, deadline=time.monotonic() + 3.1)
        )
    assert closed == [True]
    assert service.shared.lookup(real_key) is None
    with db.session() as session:
        assert session.get(Job, real_key.cache_key).last_error_code == "transient_provider"


def test_correct_reading_denied_but_personal_history_readable(system, monkeypatch):
    from app.modules.reading.catalog import get_catalog

    db, client, _ = system
    enable(monkeypatch)
    owner, _ = bootstrap(client, "husband")
    other, _ = bootstrap(client, "wife")
    h = headers(owner)
    row, _ = start(client, h, eid="cambridge-04-test-01")
    qid = "cambridge-04-test-01-q-14"
    answer = next(
        k["accepted_answers"][0]
        for k in get_catalog().keys[row["exam_id"]]["answers"]
        if k["question_id"] == qid
    )
    base = f"/api/v1/reading/attempts/{row['id']}"
    assert client.post(base + f"/ai-review/{qid}", headers=h).status_code == 409
    client.post(base + "/submit", headers=h, json=submit_payload(row, {qid: answer}))
    response = client.post(base + f"/ai-review/{qid}", headers=h)
    assert response.status_code == 200
    assert response.json()["review"]["reason"] == "correct_answer_no_ai"
    assert response.json()["retryable"] is False
    personal = PersonalReviews(db)
    context, previous = personal.load(
        ReviewRequest("reading", owner["profile"]["uid"], row["id"], qid)
    )
    assert previous is None
    historical = {
        "question_id": qid,
        "fingerprint": "historical-test",
        "review": {"evidence_status": "found", "why_user_answer_wrong": "Сохранённое объяснение"},
        "cached": False,
    }
    saved = personal.save(context, historical, "historical-test")
    replay = client.post(base + f"/ai-review/{qid}", headers=h).json()
    assert replay["saved_review_id"] == saved["saved_review_id"]
    assert replay["review"] == historical["review"]
    assert client.post(base + f"/ai-review/{qid}", headers=headers(other)).status_code == 404
    with db.session() as session:
        assert session.scalar(select(Review)) is None
        assert session.scalar(select(Job)) is None


def test_correct_publication_denied(database):
    from test_shared_reviews import artifact

    db, _, _ = database
    key = build_key(identity(category="CORRECT", accepted_variant="B"))
    repo = SharedReviewRepository(db)
    claim = repo.claim(key)
    with pytest.raises(ValueError, match="correct-answer publication"):
        repo.publish(key, claim.lease, artifact(key))
    assert repo.lookup(key) is None


@pytest.mark.parametrize(
    "answer,allowed",
    [
        ("hil road", True),
        ("hell road", True),
        ("Hill road", True),
        (" hil  road ", True),
        ("hill-road", False),
        ("hi\u0301l road", False),
        ("híl road", False),
        ("private address", False),
        ("john@example.test", False),
        ("555 011 2345", False),
        ("hil\nroad", False),
        ("hil\x00 road", False),
        ("hil\ud800 road", False),
        ("<b>hil road</b>", False),
        ("hill road and this is unrelated", False),
        ("a" * 81, False),
    ],
)
def test_exact_text_source_bounds(answer, allowed):
    assert adapters.source_bounded_answer(answer, ["Hill Road"], "Street of the venue") is allowed
    assert not adapters.source_bounded_answer(answer, ["Hill Road"], "Applicant's home address")


def test_exact_text_canonical_identity():
    from app.modules.practice.shared_reviews import EXACT_TEXT_SCHEMA, build_trusted_key

    doc = identity(question_type="note_completion", key_schema_version=EXACT_TEXT_SCHEMA)
    doc["source_provenance"]["kind"] = "listening_verified_v1"
    variants = ["hil road", "hell road", "hill road", "Hil road", "hil  road", "hil-road"]
    keys = [build_trusted_key({**doc, "answer_representation": answer}) for answer in variants]
    assert len(set(keys)) == len(variants)
    assert keys[0] == build_trusted_key({**doc, "answer_representation": "hil road"})
    assert keys[0].document["answer_representation"] == "hil road"
    for field, changed in [
        ("question_identity", "q24"),
        ("exam_identity", "other-test"),
        ("grading_key_digest", "b" * 64),
        ("prompt_version", "vnext"),
        ("validation_version", "vnext"),
    ]:
        assert build_trusted_key({**keys[0].document, field: changed}) != keys[0]


def test_exact_listening_shared_review_twenty_requests(listening, monkeypatch, tmp_path):
    import asyncio
    from threading import Barrier

    from app.modules.practice.models import SavedReviewRow

    service, client = listening_fixture(listening, monkeypatch, tmp_path)
    entry = service.catalog.keys["cambridge-04-test-01"]["answers"][0]

    # An explicitly trusted local fixture. No changes to the actual Cambridge key.
    entry.update(
        official_answer="Hill Road",
        explicit_slash_forms=["Hill Road"],
        verification={"status": "key_verified"},
    )
    from app.modules.listening import provenance

    def forbidden_hash(*args, **kwargs):
        pytest.fail("HTTP reviews must not hash audio")

    monkeypatch.setattr(provenance, "sha256_file", forbidden_hash)
    calls = []
    connections = local()

    def checkout(*_):
        connections.count = getattr(connections, "count", 0) + 1

    def checkin(*_):
        connections.count -= 1

    async def generate(module, context, authorization):
        assert getattr(connections, "count", 0) == 0
        calls.append(context["user_answer"])
        await asyncio.sleep(0.2)
        return {
            "what_happened": "Сравните написание.",
            "why": f"В ответе указано {context['user_answer']}.",
            "next_time": "Проверьте написание.",
            "segment_ids": ["s1"],
            "quote": context["segments"][0]["text"],
        }

    monkeypatch.setattr(adapters, "infer", generate)
    for alias, answer in [("husband", "hil road"), ("wife", "hil road")]:
        _, h, base, _ = completed_listening(client, alias, answer)
        if alias == "husband":
            first = (base, h)
        else:
            second = (base, h)
    gate = Barrier(20)

    def request(pair):
        gate.wait(timeout=10)
        return client.post(pair[0] + "/ai-review/1", headers=pair[1])

    event.listen(service.db.engine, "checkout", checkout)
    event.listen(service.db.engine, "checkin", checkin)
    try:
        with ThreadPoolExecutor(max_workers=20) as pool:
            responses = list(pool.map(request, [first, second] * 10))
    finally:
        event.remove(service.db.engine, "checkout", checkout)
        event.remove(service.db.engine, "checkin", checkin)
    assert all(r.status_code == 200 for r in responses), [r.text for r in responses]
    assert calls == ["hil road"]
    with service.db.session() as session:
        shared = session.scalars(select(Review)).all()
        personal = session.scalars(select(SavedReviewRow)).all()
        assert len(shared) == 1 and len(personal) == 2
        assert len({r.owner for r in personal}) == 2
    assert len({r.json()["saved_review_id"] for r in responses}) == 2
    assert len({r.json()["evidence"]["clip_start"] for r in responses}) == 1
    assert client.post(first[0] + "/ai-review/1", headers=second[1]).status_code == 404
    _, h, base, _ = completed_listening(client, "husband", "hell road")
    different = client.post(base + "/ai-review/1", headers=h)
    assert different.status_code == 200, different.text
    assert "hell road" in different.json()["why"]
    _, h, base, _ = completed_listening(client, "husband", "hil road")
    again = client.post(base + "/ai-review/1", headers=h)
    assert again.status_code == 200, again.text
    assert "hil road" in again.json()["why"]
    assert calls == ["hil road", "hell road"]
    la.transcript.cache_clear()


def test_exact_reading_shared_reuse(system, monkeypatch):
    db, client, _ = system
    enable(monkeypatch)
    calls = []

    async def generate(module, context, authorization):
        calls.append(context["user_answer"])
        return model_for(context)

    monkeypatch.setattr(adapters, "infer", generate)
    qid = "cambridge-07-test-01-q-10"
    for alias, answer in [
        ("husband", "natural selecton"),
        ("wife", "natural selecton"),
        ("husband", "natural selectiom"),
    ]:
        user, _ = bootstrap(client, alias)
        h = headers(user)
        attempt, _ = start(client, h, eid="cambridge-07-test-01")
        base = f"/api/v1/reading/attempts/{attempt['id']}"
        assert (
            client.post(
                base + "/submit", headers=h, json=submit_payload(attempt, {qid: answer})
            ).status_code
            == 200
        )
        result = client.post(base + f"/ai-review/{qid}", headers=h)
        assert result.status_code == 200, result.text
        assert result.json()["review"]["evidence_status"] == "found"
    assert calls == ["natural selecton", "natural selectiom"]
    with db.session() as session:
        assert {
            r.key_document["answer_representation"] for r in session.scalars(select(Review))
        } == {
            "natural selecton",
            "natural selectiom",
        }


@pytest.mark.parametrize("leak", ["contact", "owner", "attempt"])
def test_exact_text_private_model_output_is_not_published(system, monkeypatch, leak):
    db, client, _ = system
    enable(monkeypatch)
    user, _ = bootstrap(client, "husband")
    h = headers(user)
    attempt, _ = start(client, h, eid="cambridge-07-test-01")
    base = f"/api/v1/reading/attempts/{attempt['id']}"
    qid = "cambridge-07-test-01-q-10"
    assert (
        client.post(
            base + "/submit", headers=h, json=submit_payload(attempt, {qid: "natural selecton"})
        ).status_code
        == 200
    )
    sensitive = {
        "owner": user["profile"]["uid"],
        "attempt": attempt["id"],
        "contact": "learner@example.test",
    }[leak]

    async def generate(module, context, authorization):
        return {**model_for(context), "ielts_tip": f"Повторите разбор. {sensitive}"}

    monkeypatch.setattr(adapters, "infer", generate)
    assert client.post(base + f"/ai-review/{qid}", headers=h).status_code == 503
    with db.session() as session:
        assert session.scalar(select(Review)) is None
        assert session.scalar(select(Job)).status == "retryable_failed"


@pytest.mark.parametrize(
    "exam,number",
    [
        ("cambridge-04-test-01", 30),
        ("cambridge-04-test-02", 27),
        ("cambridge-05-test-02", 24),
    ],
)
def test_independent_matching_shared_exact_error_and_revision(
    system, monkeypatch, tmp_path, exam, number
):
    import importlib.util
    import os

    from test_reading_ai import fake_stream

    from app.modules.reading import ai_review as reading
    from app.modules.reading.ai_review import ReadingAIReview
    from app.modules.reading.router import get_reading_service

    db, client, _ = system
    enable(monkeypatch)
    calls = []
    monkeypatch.setattr(get_settings(), "reading_ai_cache_root", str(tmp_path / "private"))
    baseline = os.environ.get("ALUA_STAGE3_SOURCE_BASELINE")
    if baseline:
        spec = importlib.util.spec_from_file_location("stage3_source_before", baseline)
        before = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(before)
        monkeypatch.setattr(adapters, "source_key", before.source_key)

    async def inference(module, context, authorization):
        calls.append(1)
        return model_for(context)

    monkeypatch.setattr(adapters, "infer", inference)
    qid = f"{exam}-q-{number:02}"
    for alias in ["husband", "wife"]:
        owner, _ = bootstrap(client, alias)
        h = headers(owner)
        row, _ = start(client, h, eid=exam)
        base = f"/api/v1/reading/attempts/{row['id']}"
        # Pick a real offered option different from the frozen catalog key.
        service = get_reading_service()
        correct = next(
            k["canonical_answer"]
            for k in service.catalog.keys[exam]["answers"]
            if k["question_id"] == qid
        )
        answer = "B" if correct == "A" else "A"
        assert (
            client.post(
                base + "/submit", headers=h, json=submit_payload(row, {qid: answer})
            ).status_code
            == 200
        )
        uid = owner["profile"]["uid"]
        attempt, _ = PersonalReviews(db).load(ReviewRequest("reading", uid, row["id"], qid))
        context = ReadingAIReview(service).context(uid, row["id"], qid)
        key = adapters.source_key("reading", attempt, context, service)
        if baseline:
            assert key is None
            monkeypatch.setattr(
                reading.httpx,
                "stream",
                lambda *a, **kw: fake_stream(context, model_for(context), calls, *a, **kw),
            )
        else:
            assert key is not None, context.get("unavailable_reason")
        # Stage 1 content and answer-key revisions cannot reuse an old explanation.
        changed = copy.deepcopy(attempt)
        changed.snapshot["metadata"]["content_revision"] = "stage3-test-revision"
        assert (adapters.source_key("reading", changed, context, service) != key) or baseline
        changed = copy.deepcopy(attempt)
        frozen = next(k for k in changed.snapshot["key"]["answers"] if k["question_id"] == qid)
        frozen["canonical_answer"] = "Z"
        assert (adapters.source_key("reading", changed, context, service) != key) or baseline
        assert adapters.source_key("reading", attempt, context, service) == key
        response = client.post(base + f"/ai-review/{qid}", headers=h)
        assert response.status_code == 200, response.text
        assert client.post(base + f"/ai-review/{qid}", headers=h).status_code == 200
    assert len(calls) == (2 if baseline else 1)
    print(f"STAGE3_MATCHING {exam} q{number}: provider_calls={len(calls)}")
