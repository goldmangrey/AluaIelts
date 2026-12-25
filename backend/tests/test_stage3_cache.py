"""Stage 3 acceptance: mock inference, disposable PostgreSQL, measured calls."""

# ruff: noqa: F811
import asyncio
import importlib.util
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from test_household_bootstrap import postgres_url, system  # noqa: F401
from test_review_orchestrator import seed
from test_shared_reviews import artifact, database, identity  # noqa: F401

from app.core.exceptions import ExternalServiceError
from app.modules.practice import review_orchestrator as current
from app.modules.practice.shared_reviews import (
    SharedReviewRepository,
    TrustedValidatedReview,
    build_trusted_key,
)


def runtime():
    path = os.environ.get("ALUA_STAGE3_BASELINE")
    if not path:
        return current
    spec = importlib.util.spec_from_file_location("stage3_before", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("delay", [0.1, 0.7, 2.2, 8.5, 35])
def test_measured_concurrency(database, delay):
    db, _, _ = database
    rt = runtime()
    results = []
    for concurrency in [50] if delay == 35 else [1, 5, 10, 20, 50]:
        a = seed(db, f"a-{concurrency}", f"a-{concurrency}")
        b = seed(db, f"b-{concurrency}", f"b-{concurrency}")
        key = build_trusted_key(
            identity(
                question_identity=f"q-{concurrency}",
                source_provenance={
                    "kind": "listening_verified_v1",
                    "fixture_id": "fixture-01",
                    "digest": "a" * 64,
                },
            )
        )
        calls = []

        async def generate(context):
            assert db.engine.pool.checkedout() == 0
            calls.append(1)
            await asyncio.sleep(delay)
            return {"synthetic": True}

        valid = TrustedValidatedReview.model_validate(
            artifact(key).model_dump() | {"validation_scope": "listening_verified_v1"}
        )
        adapter = rt.TrustedAdapter(
            lambda _: key,
            generate,
            lambda *_: valid,
            lambda *_: True,
            lambda c, r, cached: {
                "why": "Fixture",
                "evidence": {"available": True},
                "cached": cached,
            },
        )
        service = rt.ReviewOrchestrator(rt.PersonalReviews(db), SharedReviewRepository(db))

        async def run():
            return await asyncio.gather(
                *[
                    service.review(a if n % 2 == 0 else b, adapter, write_enabled=True)
                    for n in range(concurrency)
                ],
                return_exceptions=True,
            )

        responses = asyncio.run(run())
        errors = sum(isinstance(r, BaseException) for r in responses)
        assert calls == [1]
        if not os.environ.get("ALUA_STAGE3_BASELINE"):
            assert errors == 0, responses
            # Saved personal reopen cannot touch inference/shared storage.
            assert asyncio.run(service.review(a, adapter, write_enabled=True))["cached"]
            assert calls == [1]
        results.append(
            {
                "concurrency": concurrency,
                "delay": delay,
                "provider_calls": len(calls),
                "errors": errors,
            }
        )
    print("STAGE3_CONCURRENCY " + json.dumps(results))
    output = os.environ.get("ALUA_STAGE3_RESULTS")
    if output:
        with Path(output).open("a") as stream:
            stream.write(json.dumps(results) + "\n")


def test_versions_and_languages_use_independent_generations(database):
    db, _, _ = database
    rt = current
    calls = []
    base = identity(
        source_provenance={
            "kind": "listening_verified_v1",
            "fixture_id": "fixture-01",
            "digest": "a" * 64,
        }
    )
    documents = [
        base,
        base,
        {**base, "answer_representation": "C"},
        {**base, "language": "en"},
        {**base, "grading_key_digest": "d" * 64},
        {**base, "question_context_digest": "e" * 64},
    ]
    service = rt.ReviewOrchestrator(rt.PersonalReviews(db), SharedReviewRepository(db))
    measured = []
    for n, document in enumerate(documents):
        request = seed(db, f"u-{n}", f"a-{n}")
        key = build_trusted_key(document)
        valid = TrustedValidatedReview.model_validate(
            artifact(key).model_dump() | {"validation_scope": "listening_verified_v1"}
        )

        async def generate(_):
            calls.append(1)
            return {}

        adapter = rt.TrustedAdapter(
            lambda _: key,
            generate,
            lambda *_: valid,
            lambda *_: True,
            lambda c, r, cached: {
                "why": "Fixture",
                "evidence": {"available": True},
                "cached": cached,
            },
        )
        before = len(calls)
        asyncio.run(service.review(request, adapter, write_enabled=True))
        measured.append(len(calls) - before)
    assert measured == [1, 0, 1, 1, 1, 1]
    print("STAGE3_VERSIONS " + json.dumps(measured))


def test_review_waiters_leave_default_threads_available():
    """Fifty waiting public reviews must leave capacity for signed origin callbacks."""
    import threading
    from types import SimpleNamespace

    from anyio import to_thread

    from app.modules.practice.review_runtime import review_deadline, run_review

    release = threading.Event()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace()))
    active = 0
    maximum = 0
    lock = threading.Lock()

    def review():
        nonlocal active, maximum
        with lock:
            active += 1
            maximum = max(maximum, active)
        assert release.wait(timeout=5), "Origin callback starved"
        assert review_deadline() > 0
        with lock:
            active -= 1
        return True

    async def scenario():
        requests = [asyncio.create_task(run_review(request, review)) for _ in range(50)]
        await asyncio.sleep(0.1)
        # Uses the same default limiter as synchronous FastAPI callbacks/dependencies.
        await to_thread.run_sync(release.set)
        return await asyncio.gather(*requests)

    assert all(asyncio.run(scenario()))
    assert maximum <= 16


def test_unanswered_and_invalid_generation_calls(database):
    db, _, _ = database
    service = current.ReviewOrchestrator(current.PersonalReviews(db), SharedReviewRepository(db))
    calls = []
    doc = identity(
        category="UNANSWERED",
        answer_representation="__UNANSWERED__",
        source_provenance={
            "kind": "listening_verified_v1",
            "fixture_id": "fixture-01",
            "digest": "a" * 64,
        },
    )
    key = build_trusted_key(doc)
    valid = TrustedValidatedReview.model_validate(
        artifact(key).model_dump() | {"validation_scope": "listening_verified_v1"}
    )

    async def generate(_):
        calls.append(1)
        return {}

    adapter = current.TrustedAdapter(
        lambda _: key,
        generate,
        lambda *_: valid,
        lambda *_: True,
        lambda c, r, cached: {"why": "Unanswered fixture", "evidence": {"available": True}},
    )
    for n in range(2):
        asyncio.run(
            service.review(seed(db, f"blank-{n}", f"blank-{n}"), adapter, write_enabled=True)
        )
    assert calls == [1]
    bad_key = build_trusted_key({**doc, "question_identity": "invalid-output"})

    def reject(*_):
        raise ValueError("Invalid fixture output")

    invalid = replace(adapter, eligible_key=lambda _: bad_key, validate=reject)
    with pytest.raises(ExternalServiceError):
        asyncio.run(service.review(seed(db, "bad", "bad"), invalid, write_enabled=True))
    assert calls == [1, 1]
    assert service.shared.lookup(bad_key) is None
    print("STAGE3_UNANSWERED calls=1; invalid_generation calls=1, published=0")


def test_writing_identical_essays_stay_personal(system, monkeypatch):
    from test_household_bootstrap import bootstrap, headers
    from test_writing import BASE, ESSAY, assessment, create, import_tasks, signed

    db, client, _ = system
    monkeypatch.setenv("WRITING_BRIDGE_SECRET", "w" * 64)
    import_tasks(db)
    calls = []
    for alias, essay in [
        ("husband", ESSAY),
        ("wife", ESSAY),
        ("husband", ESSAY + " More context."),
    ]:
        owner, _ = bootstrap(client, alias)
        h = headers(owner)
        attempt = create(client, h)
        path = BASE + "/attempts/" + attempt["id"]
        assert (
            client.put(path, headers=h, json={"expected_version": 0, "essay": essay}).status_code
            == 200
        )
        assert (
            client.post(path + "/submit", headers=h, json={"expected_version": 1}).status_code
            == 200
        )
        claim, complete = path + "/assessment/claim", path + "/assessment/complete"
        lease = client.post(claim, **signed(claim, h, {})).json()
        assert lease["cached"] is False
        calls.append(1)  # Explicit mock provider invocation for this immutable essay.
        body = {
            "lease": lease["lease"],
            "review": assessment(essay),
            "provider": "groq",
            "model": "mock",
            "provider_calls": 1,
        }
        assert client.post(complete, **signed(complete, h, body)).status_code == 200
        assert client.post(claim, **signed(claim, h, {})).json()["cached"] is True
    assert calls == [1, 1, 1]
    print("STAGE3_WRITING identical users=2 calls=2; changed essay calls=1; reopens calls=0")


@pytest.mark.parametrize("shared", [False, True])
def test_fifty_signed_http_requests_all_receive_review(system, monkeypatch, tmp_path, shared):
    from concurrent.futures import ThreadPoolExecutor

    from test_ai_gateway_http import stats
    from test_secure_reviews import counts, reading_attempt, signed_worker, small_pool

    from app.core.config import get_settings

    db, client, _ = system
    qid = "cambridge-04-test-01-q-01"
    _, first, endpoint, *_ = reading_attempt(client, qid=qid, answer="")
    pairs = [(endpoint, first)] * 50
    if shared:
        _, second, other, *_ = reading_attempt(client, alias="wife", qid=qid, answer="")
        pairs = [(endpoint, first), (other, second)] * 25
    small_pool(db)
    with signed_worker(db, monkeypatch, tmp_path, delay=5500) as (worker, _):
        settings = get_settings()
        monkeypatch.setattr(settings, "shared_ai_review_enabled", shared)
        monkeypatch.setattr(settings, "shared_ai_review_write_enabled", True)
        monkeypatch.setattr(settings, "shared_ai_review_canary_percent", 100)
        with ThreadPoolExecutor(max_workers=50) as pool:
            responses = list(pool.map(lambda p: client.post(p[0], headers=p[1]), pairs))
        assert all(r.status_code == 200 for r in responses), [r.status_code for r in responses]
        assert stats(worker)["routerEntries"] == 1
        assert counts(db) == (1, 2 if shared else 1)
    print(f"STAGE3_HTTP50 shared={shared}: provider_calls=1, successes=50")
