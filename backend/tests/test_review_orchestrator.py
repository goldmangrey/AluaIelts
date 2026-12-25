"""Synthetic inference only; coordination uses the disposable local PostgreSQL fixture."""

# ruff: noqa: F811

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import Mock

import pytest
from sqlalchemy import select, text
from test_household_bootstrap import postgres_url  # noqa: F401
from test_shared_reviews import artifact, database, expire, identity  # noqa: F401

from app.core.exceptions import ConflictError, ExternalServiceError, NotFoundError
from app.modules.practice.models import SavedReviewRow
from app.modules.practice.review_orchestrator import (
    PersonalReviews,
    ReviewOrchestrator,
    ReviewRequest,
    SyntheticAdapter,
)
from app.modules.practice.shared_review_models import SharedAIReviewJobRow as Job
from app.modules.practice.shared_reviews import SharedReviewRepository, build_key


def seed(db, uid="u1", aid="a1", *, synthetic=True):
    with db.session() as s:
        s.execute(
            text(
                "INSERT INTO learner_profiles "
                "(learner_id,display_name,created_at,updated_at,payload) "
                "VALUES (:uid,'Fixture',now(),now(),'{}') ON CONFLICT DO NOTHING"
            ),
            {"uid": uid},
        )
        s.execute(
            text(
                "INSERT INTO listening_attempts "
                "(id,learner_id,exam_id,status,version,snapshot,answers,state,result,"
                "started_at,updated_at,submitted_at) VALUES "
                "(:aid,:uid,'fixture','submitted',1,CAST(:snapshot AS jsonb),"
                "'{}','{}','{\"synthetic\": true}',now(),now(),now())"
            ),
            {
                "uid": uid,
                "aid": aid,
                "snapshot": '{"review_fixture_scope":"synthetic_fixture"}' if synthetic else "{}",
            },
        )
    return ReviewRequest("listening", uid, aid, "23")


def setup(db, key=None):
    key = key or build_key(identity())
    calls = []

    async def generate(context):
        assert db.engine.pool.checkedout() == 0
        with db.session() as s:
            assert s.scalar(text("SELECT 1")) == 1
        calls.append(context.request.uid)
        return {"synthetic": True}

    def validate(context, supplied, raw):
        assert raw == {"synthetic": True}
        assert supplied == key
        return artifact(key)

    def assemble(context, result, cached):
        return {
            "why": result.raw_review["explanation"],
            "evidence": {"available": True},
            "cached": cached,
        }

    adapter = SyntheticAdapter(
        lambda c: key,
        generate,
        validate,
        lambda c, r: r.raw_review == artifact(key).raw_review,
        assemble,
    )
    repo = SharedReviewRepository(db)
    return ReviewOrchestrator(PersonalReviews(db), repo), adapter, calls, key


def run(service, request, adapter):
    return asyncio.run(service.review(request, adapter, write_enabled=True))


def test_personal_first_and_two_users(database):
    db, _, _ = database
    first, second = seed(db), seed(db, "u2", "a2")
    service, adapter, calls, key = setup(db)
    a = run(service, first, adapter)
    b = run(service, second, adapter)
    assert calls == ["u1"]
    assert a["saved_review_id"] != b["saved_review_id"]
    assert a["cached"] is False and b["cached"] is True
    service.shared = Mock(side_effect=AssertionError("Must not access shared cache"))
    assert run(service, first, adapter) == a | {"cached": True}
    with pytest.raises(NotFoundError):
        run(service, replace(first, uid="u2"), adapter)
    with db.session() as s:
        assert len(list(s.scalars(select(SavedReviewRow)))) == 2


def test_real_attempt_rejected_even_with_write_enabled(database):
    db, _, _ = database
    request = seed(db, synthetic=False)
    service, adapter, calls, _ = setup(db)
    service.shared = Mock()
    with pytest.raises(ExternalServiceError):
        run(service, request, adapter)
    assert calls == []
    assert service.shared.mock_calls == []


@pytest.mark.parametrize("kind", ["missing", "invalidated", "mismatch", "read_only", "bad_hit"])
def test_fail_closed(database, kind):
    db, _, _ = database
    request = seed(db)
    service, adapter, calls, key = setup(db)
    if kind == "missing":
        adapter = replace(adapter, eligible_key=lambda c: None)
    if kind in {"invalidated", "mismatch", "bad_hit"}:
        claim = service.shared.claim(key)
        service.shared.publish(key, claim.lease, artifact(key))
        if kind == "invalidated":
            service.shared.invalidate(key)
        elif kind == "mismatch":
            with db.session() as s:
                s.execute(
                    text(
                        "UPDATE shared_ai_reviews SET key_document = "
                        "jsonb_set(key_document, '{language}', '\"en\"')"
                    )
                )
        else:
            adapter = replace(adapter, revalidate=lambda c, r: False)
    with pytest.raises(ExternalServiceError):
        asyncio.run(service.review(request, adapter, write_enabled=kind != "read_only"))
    assert calls == []


def test_concurrent_users_and_wait_release_pool(database, monkeypatch):
    db, _, _ = database
    a, b = seed(db), seed(db, "u2", "a2")
    service, adapter, calls, key = setup(db)
    original_sleep = asyncio.sleep
    entered, release = asyncio.Event(), asyncio.Event()

    async def generate(context):
        calls.append(1)
        assert db.engine.pool.checkedout() == 0
        entered.set()
        await release.wait()
        return {"synthetic": True}

    async def wait(delay):
        assert db.engine.pool.checkedout() == 0
        with db.session() as s:
            assert s.scalar(text("SELECT 1")) == 1
        release.set()
        await original_sleep(0)

    monkeypatch.setattr(asyncio, "sleep", wait)
    adapter = replace(adapter, generate=generate)

    async def scenario():
        owner = asyncio.create_task(service.review(a, adapter, write_enabled=True))
        await entered.wait()
        competitor = asyncio.create_task(service.review(b, adapter, write_enabled=True))
        return await asyncio.gather(owner, competitor)

    results = asyncio.run(scenario())
    assert len(calls) == 1
    assert results[0]["saved_review_id"] != results[1]["saved_review_id"]


@pytest.mark.parametrize("failure", ["validation", "timeout", "cancel", "stale"])
def test_failure_never_publishes_or_clears_new_owner(database, failure):
    db, _, _ = database
    request = seed(db)
    service, adapter, _, key = setup(db)

    async def generate(context):
        if failure == "timeout":
            raise TimeoutError()
        if failure == "cancel":
            raise asyncio.CancelledError()
        if failure == "stale":
            expire(db, key)
            assert service.shared.claim(key).status == "claimed"
        return {"bad": True}

    def validate(c, k, raw):
        if failure == "validation":
            raise ValueError("Invalid evidence")
        return artifact(k)

    adapter = replace(adapter, generate=generate, validate=validate)
    with pytest.raises(asyncio.CancelledError if failure == "cancel" else ExternalServiceError):
        run(service, request, adapter)
    assert service.shared.lookup(key) is None
    with db.session() as s:
        job = s.get(Job, key.cache_key)
        assert job.status == ("running" if failure == "stale" else "retryable_failed")
        if failure == "stale":
            assert job.fence == 2


def test_partial_success_personal_failure_recovers(database, monkeypatch):
    db, _, _ = database
    request = seed(db)
    service, adapter, calls, key = setup(db)
    original = service.personal.save
    monkeypatch.setattr(service.personal, "save", Mock(side_effect=RuntimeError("write failed")))
    with pytest.raises(RuntimeError):
        run(service, request, adapter)
    assert service.shared.lookup(key) is not None
    monkeypatch.setattr(service.personal, "save", original)
    result = run(service, request, adapter)
    assert result["cached"] is True and calls == ["u1"]


def test_personal_insert_race_and_fingerprint_recheck(database):
    db, _, _ = database
    request = seed(db)
    personal = PersonalReviews(db)
    context, _ = personal.load(request)
    response = {"evidence": {"available": True}, "cached": False}
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: personal.save(context, response, "v1"), range(2)))
    assert results[0]["saved_review_id"] == results[1]["saved_review_id"]
    with db.session() as s:
        s.execute(text('UPDATE listening_attempts SET answers=\'{"23":"D"}\''))
    with pytest.raises(ConflictError):
        personal.save(context, response, "v1")


def test_backoff_exhaustion_no_generation(database):
    from test_shared_reviews import allow_retry

    db, _, _ = database
    request = seed(db)
    service, adapter, calls, key = setup(db)
    for i in range(3):
        claim = service.shared.claim(key)
        assert claim.status == "claimed"
        service.shared.fail(claim.lease, "provider_timeout")
        with pytest.raises(ExternalServiceError):
            run(service, request, adapter)
        if i < 2:
            allow_retry(db, key)
    assert service.shared.claim(key).status == "exhausted"
    assert calls == []


def test_wait_is_bounded(database, monkeypatch):
    db, _, _ = database
    request = seed(db)
    service, adapter, calls, key = setup(db)
    service.shared.claim(key)
    waits = []

    async def sleep(delay):
        assert db.engine.pool.checkedout() == 0
        waits.append(delay)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    with pytest.raises(ExternalServiceError) as error:
        run(service, request, adapter)
    assert len(waits) == 50 and sum(waits) <= 5.001 and calls == []
    assert error.value.status_code == 503
    assert error.value.headers == {"Retry-After": "5"}


def test_coordinator_failure_no_generation(database, monkeypatch):
    from sqlalchemy.exc import OperationalError

    db, _, _ = database
    request = seed(db)
    service, adapter, calls, _ = setup(db)
    monkeypatch.setattr(service.shared, "claim", Mock(side_effect=OperationalError("", {}, None)))
    with pytest.raises(ExternalServiceError):
        run(service, request, adapter)
    assert calls == []


def test_cached_claim_race_and_same_user_other_attempt(database, monkeypatch):
    db, _, _ = database
    a, b = seed(db), seed(db, "u1", "a2")
    service, adapter, calls, key = setup(db)
    run(service, a, adapter)
    original = service.shared.lookup
    # Another worker publishes between lookup and claim; claim must return CACHED.
    monkeypatch.setattr(service.shared, "lookup", lambda k: None)
    result = run(service, b, adapter)
    assert result["cached"] is True and calls == ["u1"]
    assert original(key) is not None


def test_external_cancellation_closes_generator_and_fails_current_lease(database):
    db, _, _ = database
    request = seed(db)
    service, adapter, _, key = setup(db)
    entered, closed = asyncio.Event(), []

    async def generate(context):
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            closed.append(True)

    async def scenario():
        task = asyncio.create_task(
            service.review(request, replace(adapter, generate=generate), write_enabled=True)
        )
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    assert closed == [True] and db.engine.pool.checkedout() == 0
    assert service.shared.lookup(key) is None
    with db.session() as s:
        assert s.get(Job, key.cache_key).last_error_code == "cancelled"


def test_generation_deadline_cancels_cooperative_provider(database):
    db, _, _ = database
    request = seed(db)
    service, adapter, _, key = setup(db)
    closed = []

    async def generate(context):
        try:
            await asyncio.Event().wait()
        finally:
            closed.append(True)

    with pytest.raises(ExternalServiceError):
        run(service, request, replace(adapter, generate=generate))
    assert closed == [True] and service.shared.lookup(key) is None
    assert db.engine.pool.checkedout() == 0


def test_reading_envelope_and_completed_boundary(database):
    from datetime import UTC, datetime

    from app.modules.reading.models import ReadingAttemptRow

    db, _, _ = database
    seed(db)
    now = datetime.now(UTC)
    with db.session() as s:
        s.add(
            ReadingAttemptRow(
                id="r1",
                learner_id="u1",
                exam_id="fixture",
                dataset_version="v1",
                content_hash="a" * 64,
                content_revision="a" * 64,
                mode="passage_practice",
                selected_passage=1,
                status="submitted",
                version=1,
                started_at=now,
                submitted_at=now,
                created_at=now,
                updated_at=now,
                deadline_at=None,
                snapshot={"review_fixture_scope": "synthetic_fixture"},
                answers={},
                state={},
                result={"synthetic": True},
            )
        )
    key = build_key(identity(module="reading", category="INCORRECT", answer_representation="A"))
    service, adapter, calls, _ = setup(db, key)
    adapter = replace(
        adapter,
        assemble=lambda c, r, cached: {
            "review": {"evidence_status": "found", "explanation": "Synthetic only"},
            "cached": cached,
        },
    )
    request = ReviewRequest("reading", "u1", "r1", "23")
    result = run(service, request, adapter)
    assert result["review"]["evidence_status"] == "found"
    assert run(service, request, adapter) == result | {"cached": True}
    with db.session() as s:
        s.execute(text("UPDATE reading_attempts SET status='in_progress'"))
    with pytest.raises(ConflictError):
        run(service, request, adapter)
    assert len(calls) == 1


def test_correct_category_never_generates(database):
    db, _, _ = database
    request = seed(db)
    key = build_key(identity(category="CORRECT", accepted_variant="B"))
    service, adapter, calls, _ = setup(db, key)
    with pytest.raises(ExternalServiceError):
        run(service, request, adapter)
    assert calls == []
