"""Stage 5.3: real public API, PostgreSQL, signed HTTP, actual TS handlers; fake AI only."""

# ruff: noqa: F811
import copy
import json
import multiprocessing
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import event, func, select, text
from test_ai_gateway_http import callback_server, stats
from test_household_bootstrap import bootstrap, headers, postgres_url, system  # noqa: F401
from test_listening import listening  # noqa: F401
from test_reading import start
from test_reading_ai import submit_payload
from test_shared_adapters import completed_listening, listening_fixture

from app.core.config import get_settings
from app.db.database import Database
from app.modules.listening import ai_review as listening_ai
from app.modules.practice.ai_gateway.admission import PersonalAdmission
from app.modules.practice.ai_gateway.models import PersonalJob, Ticket
from app.modules.practice.ai_gateway.protocol import GatewayError
from app.modules.practice.ai_gateway.service import TicketService
from app.modules.practice.models import SavedReviewRow
from app.modules.practice.review_orchestrator import PersonalReviews, ReviewRequest
from app.modules.reading.ai_review import ReadingAIReview
from app.modules.reading.models import ReadingAttemptRow

ROOT = Path(__file__).resolve().parents[2]


def secure_settings(monkeypatch, tmp_path):
    settings = get_settings()
    for key, value in dict(
        ai_review_profile="SECURE_ENFORCED",
        internal_ai_gateway_enabled=True,
        ai_inference_ticket_issuance_enabled=True,
        ai_gateway_environment="local",
        ai_gateway_inference_keys=json.dumps({"inference-test": "11" * 32}),
        ai_gateway_callback_keys=json.dumps({"callback-test": "22" * 32}),
        ai_gateway_inference_kid="inference-test",
        reading_ai_cache_root=str(tmp_path / "reading"),
        listening_ai_cache_root=str(tmp_path / "listening"),
    ).items():
        monkeypatch.setattr(settings, key, value)
    return settings


def small_pool(db):
    url = str(db.engine.url)
    assert "host=%2Ftmp%2Falua-pg-" in url or "host=/tmp/alua-pg-" in url
    db.engine.dispose()
    tiny = Database(url, pool_size=1, max_overflow=0)
    db.engine, db._sessions = tiny.engine, tiny._sessions


@contextmanager
def signed_worker(db, monkeypatch, tmp_path, *, delay=0, mode="normal", invalid=False):
    settings = secure_settings(monkeypatch, tmp_path)
    svc = TicketService(db, settings)
    with callback_server(svc, monkeypatch, mode, check_connections=False) as (url, received):
        config = tmp_path / ("worker-" + uuid4().hex + ".json")
        config.write_text(
            json.dumps(
                dict(
                    delay_ms=delay,
                    invalid_output=invalid,
                    env={
                        "INTERNAL_AI_GATEWAY_ENABLED": "true",
                        "AI_REVIEW_PROFILE": "SECURE_ENFORCED",
                        "AI_GATEWAY_ENVIRONMENT": "local",
                        "AI_GATEWAY_INFERENCE_KEYS": settings.ai_gateway_inference_keys,
                        "AI_GATEWAY_CALLBACK_KEYS": settings.ai_gateway_callback_keys,
                        "AI_GATEWAY_CALLBACK_KID": "callback-test",
                        "AI_GATEWAY_CALLBACK_URL": url,
                    },
                )
            )
        )
        process = subprocess.Popen(
            ["node", str(ROOT / "web/scripts/test-ai-gateway.cjs"), "--direct", str(config)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            port = json.loads(process.stdout.readline())["port"]
            origin = f"http://127.0.0.1:{port}"
            monkeypatch.setattr(settings, "ai_gateway_worker_origin", origin)
            yield origin, received
        finally:
            process.terminate()
            stdout, stderr = process.communicate(timeout=10)
            config.with_suffix(".log").write_text(stdout + stderr)


def reading_attempt(client, alias="husband", *, qid="cambridge-07-test-01-q-07", answer="touch"):
    owner, _ = bootstrap(client, alias)
    h = headers(owner)
    eid = qid.rsplit("-q-", 1)[0]
    attempt, _ = start(client, h, eid=eid)
    base = f"/api/v1/reading/attempts/{attempt['id']}"
    assert (
        client.post(
            base + "/submit", headers=h, json=submit_payload(attempt, {qid: answer})
        ).status_code
        == 200
    )
    return owner, h, base + "/ai-review/" + qid, attempt["id"], qid


def listening_attempt(listening, monkeypatch, tmp_path, *, shared=False, answer="wrong"):
    service, client, _, _ = listening
    service, client = listening_fixture(listening, monkeypatch, tmp_path)
    # Strict Worker IDs in the synthetic transcript; no runtime corpus modification.
    path = listening_ai.TRANSCRIPTS / "cambridge-04-test-01-part-01.json"
    doc = json.loads(path.read_text())
    doc["segments"][0]["id"] = "seg-0001"
    data = json.dumps(doc).encode()
    path.write_bytes(data)
    import hashlib

    manifest = listening_ai.TRANSCRIPTS / "manifest.json"
    m = json.loads(manifest.read_text())
    m["items"][0]["sha256"] = hashlib.sha256(data).hexdigest()
    manifest.write_text(json.dumps(m))
    from app.modules.practice import shared_adapters

    provenance = shared_adapters.AUDIO_PROVENANCE
    m = json.loads(provenance.read_text())
    m["items"][0]["transcript_sha256"] = hashlib.sha256(data).hexdigest()
    provenance.write_text(json.dumps(m))
    listening_ai.transcript.cache_clear()
    monkeypatch.setattr(listening_ai, "probe_duration", lambda *_: 12)
    import app.modules.listening.catalog as catalog

    monkeypatch.setattr(catalog, "get_catalog", lambda: service.catalog)
    settings = get_settings()
    if not shared:
        monkeypatch.setattr(settings, "shared_ai_review_enabled", False)
    owner, h, base, aid = completed_listening(client, "husband", answer)
    endpoint = base + "/ai-review/1"
    aid = endpoint.split("/attempts/")[1].split("/")[0]
    return service.db, client, owner, h, endpoint, aid, "1"


def counts(db):
    with db.session() as session:
        return (
            session.scalar(select(func.count()).select_from(Ticket)),
            session.scalar(select(func.count()).select_from(SavedReviewRow)),
        )


@pytest.mark.parametrize("module", ["reading", "listening"])
def test_pool_one_public_review_actual_signed_http(
    system, listening, monkeypatch, tmp_path, module
):
    db, client, _ = system
    if module == "reading":
        owner, h, endpoint, aid, qid = reading_attempt(client)
    else:
        db, client, owner, h, endpoint, aid, qid = listening_attempt(
            listening, monkeypatch, tmp_path
        )
    small_pool(db)
    local = threading.local()
    network = []

    def checkout(*_):
        local.depth = getattr(local, "depth", 0) + 1

    def checkin(*_):
        local.depth -= 1

    event.listen(db.engine, "checkout", checkout)
    event.listen(db.engine, "checkin", checkin)
    original = httpx.AsyncClient.stream

    def stream(*args, **kwargs):
        assert getattr(local, "depth", 0) == 0
        assert "content" in kwargs and "json" not in kwargs
        assert not any(k.lower() == "authorization" for k in kwargs["headers"])
        network.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "stream", stream)
    try:
        with signed_worker(db, monkeypatch, tmp_path, delay=400) as (worker, received):
            with ThreadPoolExecutor(max_workers=2) as pool:
                pending = pool.submit(client.post, endpoint, headers=h)
                for _ in range(50):
                    if stats(worker)["routerEntries"]:
                        break
                    time.sleep(0.025)
                # A real unrelated history query can check out the only connection during HTTP.
                assert (
                    client.get(f"/api/v1/practice/reviews/{module}/{aid}", headers=h).status_code
                    == 200
                )
                response = pending.result(timeout=12)
            assert response.status_code == 200, response.text
            assert stats(worker)["routerEntries"] == 1
            assert client.post(endpoint, headers=h).json()["cached"] is True
            assert counts(db) == (1, 1)
            assert len(network) == 1
            assert all("authorization" not in {k.lower() for k in item} for item in received)
            with db.session() as session:
                assert session.scalar(select(PersonalJob)).status == "completed"
                assert session.scalar(select(Ticket)).state == "consumed"
    finally:
        event.remove(db.engine, "checkout", checkout)
        event.remove(db.engine, "checkin", checkin)


@pytest.mark.parametrize("module", ["reading", "listening"])
def test_twenty_personal_requests_one_provider(system, listening, monkeypatch, tmp_path, module):
    db, client, _ = system
    if module == "reading":
        _, h, endpoint, aid, qid = reading_attempt(client)
    else:
        db, client, _, h, endpoint, aid, qid = listening_attempt(listening, monkeypatch, tmp_path)
    small_pool(db)
    with signed_worker(db, monkeypatch, tmp_path, delay=350) as (worker, _):
        with ThreadPoolExecutor(max_workers=20) as pool:
            responses = list(pool.map(lambda _: client.post(endpoint, headers=h), range(20)))
        assert any(r.status_code == 200 for r in responses), [r.text for r in responses]
        assert all(r.status_code in {200, 429, 503} for r in responses)
        assert stats(worker)["routerEntries"] == 1
        assert counts(db) == (1, 1)


@pytest.mark.parametrize("module", ["reading", "listening"])
@pytest.mark.parametrize("mode", ["unavailable", "lost", "redirect", "oversized", "slow"])
def test_faults_no_unsigned_fallback(system, listening, monkeypatch, tmp_path, module, mode):
    db, client, _ = system
    if module == "reading":
        _, h, endpoint, *_ = reading_attempt(client)
    else:
        db, client, _, h, endpoint, *_ = listening_attempt(listening, monkeypatch, tmp_path)
    small_pool(db)
    with signed_worker(db, monkeypatch, tmp_path, mode=mode) as (worker, _):
        first = client.post(endpoint, headers=h)
        assert first.status_code == 503, first.text
        assert client.post(endpoint, headers=h).status_code == 503
        assert stats(worker)["routerEntries"] == 0
        with db.session() as session:
            job = session.scalar(select(PersonalJob))
            ticket = session.scalar(select(Ticket))
            assert job.status == "retryable_failed"
            if mode in {"lost", "oversized", "slow"}:
                assert ticket.state == "consumed" and job.last_error_code == "consumed_unknown"
            else:
                assert ticket.state == "revoked"


def test_partial_configuration_fails_closed(system, monkeypatch, tmp_path):
    db, client, _ = system
    _, h, endpoint, *_ = reading_attempt(client)
    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        monkeypatch.setattr(get_settings(), "ai_inference_ticket_issuance_enabled", False)
        assert client.post(endpoint, headers=h).status_code == 503
        assert stats(worker)["routerEntries"] == 0 and counts(db) == (0, 0)


def test_valid_private_cache_recovers_save_failure_without_inference(system, monkeypatch, tmp_path):
    db, client, _ = system
    _, h, endpoint, *_ = reading_attempt(client)
    original = PersonalAdmission.complete
    monkeypatch.setattr(
        PersonalAdmission,
        "complete",
        lambda *_: (_ for _ in ()).throw(
            __import__("sqlalchemy").exc.OperationalError(
                "test-save", {}, Exception("synthetic failure")
            )
        ),
    )
    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        assert client.post(endpoint, headers=h).status_code == 503
        monkeypatch.setattr(PersonalAdmission, "complete", original)
        second = client.post(endpoint, headers=h)
        assert second.status_code == 200, second.text
        assert second.json()["cached"] is True
        assert stats(worker)["routerEntries"] == 1 and counts(db) == (1, 1)


@pytest.mark.parametrize("module", ["reading", "listening"])
def test_signed_shared_two_users_one_generation(system, listening, monkeypatch, tmp_path, module):
    db, client, _ = system
    if module == "reading":
        _, first, endpoint, aid, qid = reading_attempt(
            client, qid="cambridge-04-test-01-q-01", answer=""
        )
        _, second, other, _, _ = reading_attempt(client, alias="wife", qid=qid, answer="")
    else:
        db, client, _, first, endpoint, aid, qid = listening_attempt(
            listening, monkeypatch, tmp_path, shared=True, answer=""
        )
        _, second, base, _ = completed_listening(client, "wife", "")
        other = base + "/ai-review/1"
    with signed_worker(db, monkeypatch, tmp_path, delay=200) as (worker, _):
        settings = get_settings()
        monkeypatch.setattr(settings, "shared_ai_review_enabled", True)
        monkeypatch.setattr(settings, "shared_ai_review_write_enabled", True)
        monkeypatch.setattr(settings, "shared_ai_review_canary_percent", 100)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda pair: client.post(pair[0], headers=pair[1]),
                    [(endpoint, first), (other, second)],
                )
            )
        assert all(r.status_code == 200 for r in results), [r.text for r in results]
        assert stats(worker)["routerEntries"] == 1
        assert counts(db) == (1, 2)
        from app.modules.practice.shared_review_models import SharedAIReviewRow

        with db.session() as session:
            assert session.scalar(select(func.count()).select_from(SharedAIReviewRow)) == 1
            assert session.scalar(select(Ticket)).scope == "shared"
            assert session.scalar(select(func.count()).select_from(PersonalJob)) == 0
        assert client.post(endpoint, headers=second).status_code == 404


@pytest.mark.parametrize("module", ["reading", "listening"])
def test_correct_and_source_unavailable_never_issue(
    system, listening, monkeypatch, tmp_path, module
):
    db, client, _ = system
    if module == "reading":
        from app.modules.reading.catalog import get_catalog

        qid = "cambridge-07-test-01-q-07"
        key = next(
            k
            for k in get_catalog().keys["cambridge-07-test-01"]["answers"]
            if k["question_id"] == qid
        )
        _, h, endpoint, aid, qid = reading_attempt(
            client, qid=qid, answer=key["accepted_answers"][0]
        )
    else:
        db, client, _, h, endpoint, aid, qid = listening_attempt(
            listening, monkeypatch, tmp_path, answer="shopping"
        )
    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        result = client.post(endpoint, headers=h)
        assert result.status_code in {200, 422}, result.text
        assert counts(db) == (0, 0) and stats(worker)["routerEntries"] == 0


def process_admit(url, request, gate, queue):
    db = Database(url, pool_size=1, max_overflow=0)
    try:
        context, _ = PersonalReviews(db).load(request)
        gate.wait(timeout=15)
        result = PersonalAdmission(db).acquire(context)
        queue.put(result.status)
    finally:
        db.engine.dispose()


def test_personal_acquisition_across_processes(system):
    db, client, _ = system
    owner, _, _, aid, qid = reading_attempt(client)
    request = ReviewRequest("reading", owner["profile"]["uid"], aid, qid)
    ctx = multiprocessing.get_context("spawn")
    gate = ctx.Barrier(4)
    queue = ctx.Queue()
    processes = [
        ctx.Process(target=process_admit, args=(str(db.engine.url), request, gate, queue))
        for _ in range(4)
    ]
    for process in processes:
        process.start()
    results = [queue.get(timeout=25) for _ in processes]
    for process in processes:
        process.join(timeout=10)
        assert process.exitcode == 0
    assert results.count("claimed") == 1 and results.count("running") == 3


def test_fencing_renewal_failure_and_expired_recovery(system):
    db, client, _ = system
    owner, _, _, aid, qid = reading_attempt(client)
    request = ReviewRequest("reading", owner["profile"]["uid"], aid, qid)
    context, _ = PersonalReviews(db).load(request)
    repo = PersonalAdmission(db)
    first = repo.acquire(context).claim
    repo.renew(first)
    repo.fail(first)
    assert repo.acquire(context).status == "retry_later"
    with db.session() as session:
        job = session.scalar(select(PersonalJob))
        job.next_retry_at = job.updated_at
    second = repo.acquire(context).claim
    assert second.fence == first.fence + 1
    for operation in [
        lambda: repo.fail(first),
        lambda: repo.renew(first),
        lambda: repo.complete(context, first, {}, "fixture"),
    ]:
        with pytest.raises(GatewayError):
            operation()
    with db.session() as session:
        job = session.scalar(select(PersonalJob))
        job.updated_at = job.created_at
        job.lease_expires_at = job.created_at + timedelta(microseconds=1)
    assert repo.acquire(context).status == "retry_later"
    with db.session() as session:
        job = session.scalar(select(PersonalJob))
        job.next_retry_at = job.updated_at
    assert repo.acquire(context).claim.fence == second.fence + 1


def test_different_frozen_input_has_separate_admission(system):
    db, client, _ = system
    owner, _, _, aid, qid = reading_attempt(client)
    req = ReviewRequest("reading", owner["profile"]["uid"], aid, qid)
    first, _ = PersonalReviews(db).load(req)
    repo = PersonalAdmission(db)
    a = repo.acquire(first).claim
    with db.session() as session:
        row = session.get(ReadingAttemptRow, aid)
        row.answers = {**row.answers, qid: "different"}
    second, _ = PersonalReviews(db).load(req)
    b = repo.acquire(second).claim
    assert first.input_hash != second.input_hash and a.identity != b.identity
    with pytest.raises(Exception):
        repo.complete(first, a, {}, "fixture")


@pytest.mark.parametrize(
    "secure", [True, False, "degraded"], ids=["secure", "legacy-default", "degraded"]
)
def test_browser_secure_and_legacy_reading_listening(listening, monkeypatch, tmp_path, secure):
    import os
    from datetime import UTC, datetime

    import uvicorn
    from test_reading_ai import model_for

    from app.modules.practice.reviews import fingerprint
    from app.modules.reading import ai_review as reading_ai
    from app.modules.reading.catalog import get_catalog
    from app.modules.reading.router import get_reading_service

    db, client, owner, _, _, _, _ = listening_attempt(listening, monkeypatch, tmp_path)
    settings = secure_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(settings, "internal_ai_gateway_enabled", secure)
    monkeypatch.setattr(
        settings, "ai_review_profile", "SECURE_ENFORCED" if secure else "LEGACY_COMPAT"
    )
    monkeypatch.setattr(settings, "ai_gateway_worker_origin", "http://127.0.0.1:3328")
    monkeypatch.setattr(
        settings, "reading_ai_worker_url", "http://127.0.0.1:3328/api/reading/explain"
    )
    monkeypatch.setattr(
        settings, "listening_ai_worker_url", "http://127.0.0.1:3328/api/listening/explain"
    )
    if secure:
        small_pool(db)
    # Browser coverage exercises several distinct explanations; quota has dedicated tests.
    from contextlib import contextmanager

    allowance = reading_ai.allowance

    @contextmanager
    def browser_allowance(uid):
        with reading_ai._guard:
            item = reading_ai._usage.get(uid)
            if item and not item["busy"]:
                item["count"] = 0
        with allowance(uid):
            yield

    monkeypatch.setattr(reading_ai, "allowance", browser_allowance)
    fixture = dict(
        token=owner["token"],
        uid=owner["profile"]["uid"],
        secure=bool(secure),
        degraded=secure == "degraded",
        output=str(tmp_path / "browser-output"),
    )
    qid = "cambridge-07-test-01-q-07"
    catalog = get_catalog()
    correct7 = next(
        k for k in catalog.keys["cambridge-07-test-01"]["answers"] if k["question_id"] == qid
    )["accepted_answers"][0]
    correct1 = catalog.keys["cambridge-07-test-01"]["answers"][0]["accepted_answers"][0]
    for name in ["desktop", "mobile"]:
        device, _ = bootstrap(client, "husband")
        h = headers(device)
        attempt, _ = start(client, h, eid="cambridge-07-test-01")
        base = f"/api/v1/reading/attempts/{attempt['id']}"
        assert (
            client.post(
                base + "/submit",
                headers=h,
                json=submit_payload(attempt, {qid: "touch", "cambridge-07-test-01-q-01": correct1}),
            ).status_code
            == 200
        )
        with db.session() as session:
            row = session.get(ReadingAttemptRow, attempt["id"])
            snapshot = copy.deepcopy(row.snapshot)
            snapshot["metadata"].setdefault("warnings", []).append(
                {"code": "missing_diagram", "question_id": "cambridge-07-test-01-q-09"}
            )
            row.snapshot = snapshot
        _, _, _, history_aid, _ = reading_attempt(client, qid=qid, answer=correct7)
        ctx = ReadingAIReview(get_reading_service()).context(fixture["uid"], history_aid, qid)
        historical = {**ctx, "unavailable_reason": None}
        raw = model_for(historical)
        review = reading_ai.validate(historical, raw)
        with db.session() as session:
            row = session.get(ReadingAttemptRow, history_aid)
            session.add(
                SavedReviewRow(
                    id=str(uuid4()),
                    owner=fixture["uid"],
                    module="reading",
                    attempt_id=history_aid,
                    question_id=qid,
                    input_hash=fingerprint(row),
                    review_type="question_explanation",
                    response=dict(
                        question_id=qid,
                        fingerprint=ctx["fingerprint"],
                        review=review,
                        cached=True,
                        source_status=ctx["source_status"],
                    ),
                    generation={},
                    created_at=datetime.now(UTC),
                )
            )
        _, _, listening_base, listening_id = completed_listening(client, "husband", "wrong")
        _, _, _, listening_history = completed_listening(client, "husband", "shopping")
        from app.modules.listening.models import ListeningAttemptRow

        with db.session() as session:
            row = session.get(ListeningAttemptRow, listening_history)
            session.add(
                SavedReviewRow(
                    id=str(uuid4()),
                    owner=fixture["uid"],
                    module="listening",
                    attempt_id=listening_history,
                    question_id="1",
                    input_hash=fingerprint(row),
                    review_type="question_explanation",
                    response=dict(
                        what_happened="Исторический сохранённый разбор.",
                        why="Ответ совпадает с ключом.",
                        next_time="Сравните с цитатой.",
                        evidence=dict(
                            available=True,
                            part=1,
                            reason=None,
                            quote="shopping",
                            segment_ids=["seg-0001"],
                            clip_start=0,
                            clip_end=8,
                        ),
                    ),
                    generation={},
                    created_at=datetime.now(UTC),
                )
            )
        active_reading, _ = start(client, h, eid="cambridge-18-test-01")
        fixture[name] = dict(
            reading_active=active_reading["id"],
            reading=attempt["id"],
            reading_history=history_aid,
            listening=listening_id,
            listening_history=listening_history,
        )
    # Create active attempts only after all completed fixtures exist: Listening
    # intentionally defaults to reuse_active=True for ordinary clients.
    for name in ["desktop", "mobile"]:
        active = client.post(
            "/api/v1/listening/attempts",
            headers=headers(owner),
            json={
                "event_id": str(uuid4()),
                "exam_id": "cambridge-04-test-01",
                "reuse_active": False,
            },
        ).json()
        assert active["status"] == "in_progress"
        fixture[name]["listening_active"] = active["id"]
    if secure == "degraded":
        with signed_worker(db, monkeypatch, tmp_path):
            for name in ["desktop", "mobile"]:
                ids = fixture[name]
                assert (
                    client.post(
                        f"/api/v1/reading/attempts/{ids['reading']}/ai-review/cambridge-07-test-01-q-07",
                        headers=headers(owner),
                    ).status_code
                    == 200
                )
                assert (
                    client.post(
                        f"/api/v1/listening/attempts/{ids['listening']}/ai-review/1",
                        headers=headers(owner),
                    ).status_code
                    == 200
                )
        monkeypatch.setattr(settings, "ai_gateway_worker_origin", "http://127.0.0.1:3328")
        monkeypatch.setattr(settings, "ai_review_profile", "SECURE_DEGRADED")
    path = tmp_path / "browser.json"
    path.write_text(json.dumps(fixture))
    server = uvicorn.Server(
        uvicorn.Config(client.app, host="127.0.0.1", port=3428, log_level="warning", lifespan="off")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(0.025)
        assert server.started
        subprocess.run(
            ["node", "scripts/test-secure-reviews.mjs"],
            cwd=ROOT / "web",
            env={**os.environ, "ALUA_SECURE_BROWSER_FIXTURE": str(path)},
            check=True,
            timeout=360,
        )
        result = json.loads((tmp_path / "browser-output/results.json").read_text())
        assert len(result["checks"]) == 2 and all(x["passed"] for x in result["checks"])
        with db.session() as session:
            issued = session.scalar(select(func.count()).select_from(Ticket))
            assert issued > 0 if secure else issued == 0
    finally:
        server.should_exit = True
        thread.join(timeout=10)


@pytest.fixture(autouse=True)
def reject_unsigned_in_secure_mode(monkeypatch):
    transcript_reader = listening_ai.transcript
    for cls in [ReadingAIReview, listening_ai.AIReview]:
        original = cls._legacy_infer

        def legacy(self, *args, _original=original, **kwargs):
            assert not get_settings().internal_ai_gateway_enabled, "Unsigned fallback forbidden"
            return _original(self, *args, **kwargs)

        monkeypatch.setattr(cls, "_legacy_infer", legacy)
    yield
    transcript_reader.cache_clear()


@pytest.mark.parametrize("phase", ["acquire", "issue", "redeem"])
def test_database_interruption_never_generates(system, monkeypatch, tmp_path, phase):
    from sqlalchemy.exc import OperationalError

    db, client, _ = system
    _, h, endpoint, *_ = reading_attempt(client)

    def fail(*_, **__):
        raise OperationalError("synthetic-db", {}, Exception("unavailable"))

    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        if phase == "acquire":
            monkeypatch.setattr(PersonalAdmission, "acquire", fail)
        if phase == "issue":
            monkeypatch.setattr(TicketService, "issue", fail)
        if phase == "redeem":
            monkeypatch.setattr(TicketService, "redeem", fail)
        assert client.post(endpoint, headers=h).status_code == 503
        assert stats(worker)["routerEntries"] == 0
        assert counts(db)[1] == 0


def test_atomic_completion_commit_failure_recovers_private_result(system, monkeypatch, tmp_path):
    from sqlalchemy.exc import OperationalError

    db, client, _ = system
    _, h, endpoint, *_ = reading_attempt(client)

    def fail(connection, cursor, statement, parameters, context, executemany):
        if (
            statement.startswith("UPDATE personal_ai_review_jobs")
            and parameters.get("status") == "completed"
        ):
            raise OperationalError("synthetic-completion", {}, Exception("completion write failed"))

    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        event.listen(db.engine, "before_cursor_execute", fail)
        try:
            assert client.post(endpoint, headers=h).status_code == 503
        finally:
            event.remove(db.engine, "before_cursor_execute", fail)
        assert counts(db) == (1, 0)
        with db.session() as session:
            assert session.scalar(select(PersonalJob)).status == "retryable_failed"
        assert client.post(endpoint, headers=h).status_code == 200
        assert counts(db) == (1, 1) and stats(worker)["routerEntries"] == 1


@pytest.mark.parametrize("when", ["before_redeem", "before_save"])
def test_changed_input_never_generates_or_saves_stale(system, monkeypatch, tmp_path, when):
    db, client, _ = system
    _, h, endpoint, aid, qid = reading_attempt(client)

    def mutate():
        with db.session() as session:
            row = session.get(ReadingAttemptRow, aid)
            row.answers = {**row.answers, qid: "different"}

    if when == "before_redeem":
        original = TicketService.issue

        def issue(*args, **kwargs):
            result = original(*args, **kwargs)
            mutate()
            return result

        monkeypatch.setattr(TicketService, "issue", issue)
    else:
        original = PersonalAdmission.complete

        def complete(*args, **kwargs):
            mutate()
            return original(*args, **kwargs)

        monkeypatch.setattr(PersonalAdmission, "complete", complete)
    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        assert client.post(endpoint, headers=h).status_code == 503
        assert counts(db)[1] == 0
        assert stats(worker)["routerEntries"] == (0 if when == "before_redeem" else 1)


def test_shared_stale_input_cannot_publish(system, monkeypatch, tmp_path):
    from app.modules.practice.shared_review_models import SharedAIReviewRow
    from app.modules.practice.shared_reviews import SharedReviewRepository

    db, client, _ = system
    _, h, endpoint, aid, qid = reading_attempt(client, qid="cambridge-04-test-01-q-01", answer="")
    original = SharedReviewRepository.publish

    def publish(*args, **kwargs):
        with db.session() as session:
            row = session.get(ReadingAttemptRow, aid)
            row.answers = {**row.answers, qid: "different"}
        return original(*args, **kwargs)

    monkeypatch.setattr(SharedReviewRepository, "publish", publish)
    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        for name, value in [
            ("shared_ai_review_enabled", True),
            ("shared_ai_review_write_enabled", True),
            ("shared_ai_review_canary_percent", 100),
        ]:
            monkeypatch.setattr(get_settings(), name, value)
        assert client.post(endpoint, headers=h).status_code == 503
        with db.session() as session:
            assert session.scalar(select(func.count()).select_from(SharedAIReviewRow)) == 0
        assert stats(worker)["routerEntries"] == 1


def process_review(url, owner, aid, qid, origin, cache_root, gate, queue):
    import os

    from app.modules.reading.catalog import get_catalog
    from app.modules.reading.repository import ReadingRepository
    from app.modules.reading.service import ReadingService

    os.environ.update(
        DATABASE_URL=url,
        APP_ENV="local",
        INTERNAL_AI_GATEWAY_ENABLED="true",
        AI_INFERENCE_TICKET_ISSUANCE_ENABLED="true",
        AI_GATEWAY_ENVIRONMENT="local",
        AI_GATEWAY_INFERENCE_KEYS=json.dumps({"inference-test": "11" * 32}),
        AI_GATEWAY_CALLBACK_KEYS=json.dumps({"callback-test": "22" * 32}),
        AI_GATEWAY_INFERENCE_KID="inference-test",
        AI_GATEWAY_WORKER_ORIGIN=origin,
        READING_AI_CACHE_ROOT=cache_root,
        SHARED_AI_REVIEW_ENABLED="false",
    )
    get_settings.cache_clear()
    db = Database(url, pool_size=1, max_overflow=0)
    try:
        ai = ReadingAIReview(ReadingService(ReadingRepository(db), get_catalog()))
        gate.wait(timeout=15)
        try:
            result = ai.explain(owner, aid, qid, "")
            queue.put((True, result.get("saved_review_id")))
        except Exception as exc:
            from app.core.exceptions import AluaError

            if not isinstance(exc, AluaError):
                raise
            queue.put((False, exc.status_code))
    finally:
        db.engine.dispose()


def test_independent_backend_processes_signed_generation(system, monkeypatch, tmp_path):
    db, client, _ = system
    owner, _, _, aid, qid = reading_attempt(client)
    with signed_worker(db, monkeypatch, tmp_path, delay=500) as (worker, _):
        ctx = multiprocessing.get_context("spawn")
        gate = ctx.Barrier(4)
        queue = ctx.Queue()
        processes = [
            ctx.Process(
                target=process_review,
                args=(
                    str(db.engine.url),
                    owner["profile"]["uid"],
                    aid,
                    qid,
                    worker,
                    str(tmp_path / "reading"),
                    gate,
                    queue,
                ),
            )
            for _ in range(4)
        ]
        for process in processes:
            process.start()
        results = [queue.get(timeout=30) for _ in processes]
        for process in processes:
            process.join(timeout=10)
            assert process.exitcode == 0
        assert any(success for success, _ in results)
        assert stats(worker)["routerEntries"] == 1 and counts(db) == (1, 1)


def test_invalid_configuration_and_unreachable_worker_fail_closed(system, monkeypatch, tmp_path):
    db, client, _ = system
    _, h, endpoint, *_ = reading_attempt(client)
    secure_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(get_settings(), "ai_gateway_worker_origin", "http://127.0.0.1:1")
    assert client.post(endpoint, headers=h).status_code == 503
    with db.session() as session:
        assert session.scalar(select(Ticket)).state == "revoked"
        assert session.scalar(select(PersonalJob)).last_error_code == "preconsume_failed"
    assert counts(db) == (1, 0)


def test_async_transport_cancellation_burns_ticket(system, monkeypatch, tmp_path):
    import asyncio

    from app.modules.practice.ai_gateway.transport import infer

    db, client, _ = system
    owner, _, _, aid, qid = reading_attempt(client)
    req = ReviewRequest("reading", owner["profile"]["uid"], aid, qid)
    context, _ = PersonalReviews(db).load(req)
    repo = PersonalAdmission(db)
    claim = repo.acquire(context).claim
    with signed_worker(db, monkeypatch, tmp_path, delay=1200) as (worker, _):

        async def cancel():
            task = asyncio.create_task(infer(db, req, claim))
            for _ in range(100):
                await asyncio.sleep(0.025)
                with db.session() as session:
                    consumed = session.scalar(select(Ticket.state)) == "consumed"
                if consumed:
                    break
            assert consumed
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        asyncio.run(cancel())
        repo.fail(claim)
        assert db.engine.pool.checkedout() == 0
        assert repo.acquire(context).status == "retry_later"
        assert stats(worker)["routerEntries"] <= 1


def test_unknown_consumption_survives_cache_recovery_crash_and_cleanup(
    system, monkeypatch, tmp_path
):
    db, client, _ = system
    owner, h, endpoint, aid, qid = reading_attempt(client)
    req = ReviewRequest("reading", owner["profile"]["uid"], aid, qid)
    with signed_worker(db, monkeypatch, tmp_path, mode="lost") as (worker, _):
        assert client.post(endpoint, headers=h).status_code == 503
        context, _ = PersonalReviews(db).load(req)
        repo = PersonalAdmission(db)
        assert repo.acquire(context, cache_recovery=True).claim is not None
        # Simulated cache-only recoverer crashes. Its new fence must not erase prior consumption.
        with db.session() as session:
            job = session.scalar(select(PersonalJob))
            job.updated_at = job.created_at
            job.lease_expires_at = job.created_at + timedelta(microseconds=1)
            session.execute(
                text(
                    "UPDATE ai_inference_tickets SET issued_at=issued_at-interval '10 days', "
                    "expires_at=expires_at-interval '10 days', "
                    "consumed_at=consumed_at-interval '10 days'"
                )
            )
        TicketService(db, get_settings()).cleanup(retention_days=1)
        assert counts(db) == (1, 0)
        assert repo.acquire(context).status == "retry_later"
        with db.session() as session:
            assert session.scalar(select(PersonalJob)).last_error_code == "consumed_unknown"


@pytest.mark.parametrize(
    "status,body",
    [(401, b"{}"), (409, b"{}"), (503, b"{}"), (200, b"not JSON"), (200, b" " * 20001)],
)
def test_http_response_faults_bound_and_never_fallback(system, monkeypatch, tmp_path, status, body):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    db, client, _ = system
    _, h, endpoint, *_ = reading_attempt(client)
    secure_settings(monkeypatch, tmp_path)
    captured = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            captured.append((self.path, dict(self.headers)))
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setattr(
        get_settings(), "ai_gateway_worker_origin", f"http://127.0.0.1:{server.server_port}"
    )
    try:
        assert client.post(endpoint, headers=h).status_code == 503
        assert len(captured) == 1 and captured[0][0] == "/api/internal/ai/reading/infer"
        assert "authorization" not in {name.lower() for name in captured[0][1]}
        assert counts(db) == (1, 0)
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


@pytest.mark.parametrize("failure", ["invalid_evidence", "slow_provider", "expired_lease"])
def test_consumed_generation_failure_never_duplicates(system, monkeypatch, tmp_path, failure):
    from app.modules.practice.ai_gateway import personal
    from app.modules.practice.ai_gateway.transport import infer

    db, client, _ = system
    _, h, endpoint, *_ = reading_attempt(client)
    if failure in {"slow_provider", "expired_lease"}:

        async def transport(*args, **kwargs):
            if failure == "slow_provider":
                kwargs["budget"] = 6
            result = await infer(*args, **kwargs)
            if failure == "expired_lease":
                with db.session() as session:
                    job = session.scalar(select(PersonalJob))
                    job.updated_at = job.created_at
                    job.lease_expires_at = job.created_at + timedelta(microseconds=1)
            return result

        monkeypatch.setattr(personal, "infer", transport)
    with signed_worker(
        db,
        monkeypatch,
        tmp_path,
        delay=5500 if failure == "slow_provider" else 0,
        invalid=failure == "invalid_evidence",
    ) as (worker, _):
        assert client.post(endpoint, headers=h).status_code == 503
        assert client.post(endpoint, headers=h).status_code == 503
        assert stats(worker)["routerEntries"] == 1 and counts(db) == (1, 0)
        with db.session() as session:
            assert session.scalar(select(Ticket)).state == "consumed"
            assert session.scalar(select(PersonalJob)).last_error_code == "consumed_unknown"


def test_unapproved_listening_source_uses_personal_only(listening, monkeypatch, tmp_path):
    db, client, _, h, endpoint, *_ = listening_attempt(listening, monkeypatch, tmp_path)
    from app.modules.practice import shared_adapters

    monkeypatch.setattr(shared_adapters, "AUDIO_PROVENANCE", tmp_path / "missing-provenance.json")
    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        for key, value in [
            ("shared_ai_review_enabled", True),
            ("shared_ai_review_write_enabled", True),
            ("shared_ai_review_canary_percent", 100),
        ]:
            monkeypatch.setattr(get_settings(), key, value)
        result = client.post(endpoint, headers=h)
        assert result.status_code == 200, result.text
        with db.session() as session:
            assert session.scalar(select(Ticket)).scope == "personal"
        assert stats(worker)["routerEntries"] == 1


def test_listening_unavailable_source_never_issues(listening, monkeypatch, tmp_path):
    db, client, _, h, endpoint, *_ = listening_attempt(listening, monkeypatch, tmp_path)
    doc = copy.deepcopy(listening_ai.transcript(4, 1, 1))
    doc["complete"] = False
    monkeypatch.setattr(listening_ai, "transcript", lambda *_: doc)
    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        result = client.post(endpoint, headers=h)
        assert result.status_code == 200 and result.json()["evidence"]["available"] is False
        assert counts(db) == (0, 0) and stats(worker)["routerEntries"] == 0


def test_security_telemetry_omits_credentials_and_learner_answer(
    system, monkeypatch, tmp_path, caplog
):
    db, client, _ = system
    _, h, endpoint, *_ = reading_attempt(client, answer="SECURE_LEARNER_PRIVATE_MARKER")
    with signed_worker(db, monkeypatch, tmp_path):
        assert client.post(endpoint, headers=h).status_code == 200
    logged = caplog.text + "\n".join(p.read_text() for p in tmp_path.glob("worker-*.log"))
    for forbidden in ["SECURE_LEARNER_PRIVATE_MARKER", "11" * 32, "22" * 32, "alua_dev_"]:
        assert forbidden not in logged
