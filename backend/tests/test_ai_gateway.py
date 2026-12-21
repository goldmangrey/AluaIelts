"""Real disposable PostgreSQL, real SQL locks/constraints. Synthetic context is explicit."""

# ruff: noqa: F811
import copy
import json
import multiprocessing
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, inspect, select, text
from test_household_bootstrap import postgres_url  # noqa: F401
from test_shared_reviews import database, identity  # noqa: F401

from app.core.config import Settings
from app.db.database import Database
from app.modules.practice.ai_gateway import service as gateway_module
from app.modules.practice.ai_gateway.models import PersonalJob, Ticket
from app.modules.practice.ai_gateway.protocol import Claim, GatewayError, Redemption, parse, sha
from app.modules.practice.ai_gateway.service import TicketService
from app.modules.practice.review_orchestrator import ReviewRequest
from app.modules.practice.shared_reviews import SharedReviewRepository, build_key
from app.modules.reading.ai_review import ReadingAIReview
from app.modules.reading.models import ReadingAttemptRow

ROOT = Path(__file__).resolve().parents[2]


def settings():
    return Settings(
        _env_file=None,
        internal_ai_gateway_enabled=True,
        ai_inference_ticket_issuance_enabled=True,
        ai_gateway_environment="local",
        ai_gateway_inference_keys=json.dumps({"inference-test": "11" * 32}),
        ai_gateway_callback_keys=json.dumps({"callback-test": "22" * 32}),
        ai_gateway_inference_kid="inference-test",
    )


@pytest.fixture
def gateway(database, monkeypatch):
    db, cfg, url = database
    req = ReviewRequest("reading", "fixture", str(uuid4()), "q1")
    now = datetime.now(UTC)
    with db.session() as session:
        session.execute(
            text(
                "INSERT INTO learner_profiles "
                "(learner_id,display_name,created_at,updated_at,payload) "
                "VALUES ('fixture','Fixture',now(),now(),'{}')"
            )
        )
        session.add(
            ReadingAttemptRow(
                id=req.attempt_id,
                learner_id=req.uid,
                exam_id="synthetic",
                status="submitted",
                dataset_version="synthetic",
                content_hash="a" * 64,
                content_revision="a" * 64,
                mode="passage_practice",
                selected_passage=1,
                deadline_at=None,
                created_at=now,
                version=1,
                snapshot={"review_fixture_scope": "synthetic_fixture"},
                answers={"q1": "touch"},
                state={},
                result={
                    "positions": [
                        {"question_id": "q1", "is_correct": False, "user_answer": "touch"}
                    ]
                },
                started_at=now,
                updated_at=now,
                submitted_at=now,
            )
        )
    ctx = copy.deepcopy(
        json.loads((ROOT / "web/tests/fixtures/reading-ai-cases.json").read_text())["context"]
    )
    ctx.update(learner_id=req.uid, attempt_id=req.attempt_id, fingerprint="b" * 64)
    monkeypatch.setattr(ReadingAIReview, "context", lambda *_: copy.deepcopy(ctx))
    key = build_key(identity(module="reading"))
    monkeypatch.setattr(gateway_module, "source_key", lambda *_: key)
    svc = TicketService(db, settings())
    return svc, req, ctx, key, url, cfg


def issued(gateway, scope="personal"):
    svc, req, _, key, _, _ = gateway
    if scope == "personal":
        claim = svc.personal_claim(req)
    else:
        lease = (
            SharedReviewRepository(svc.db).claim(key, lease_seconds=65, overall_seconds=65).lease
        )
        claim = Claim(
            kind="shared", identity=key.cache_key, fence=lease.fence, lease_token=str(lease.token)
        )
    raw, headers = svc.issue(req, claim)
    obj = parse(raw)
    return (
        obj,
        raw,
        headers,
        Redemption(inference=obj, inference_body_sha256=sha(raw), redemption_id=str(uuid4())),
    )


def test_migration_schema(gateway):
    svc, *_ = gateway
    schema = inspect(svc.db.engine)
    assert {"personal_ai_review_jobs", "ai_inference_tickets"} <= set(schema.get_table_names())
    assert len(schema.get_check_constraints("ai_inference_tickets")) == 8
    assert {x["name"] for x in schema.get_indexes("ai_inference_tickets")} >= {
        "ix_ai_ticket_expiry",
        "ix_ai_ticket_cleanup",
    }


@pytest.mark.parametrize("scope", ["personal", "shared"])
def test_issue_consume_once_and_no_held_connection(gateway, scope):
    svc, req, *_ = gateway
    obj, raw, headers, redemption = issued(gateway, scope)
    assert svc.db.engine.pool.checkedout() == 0
    assert headers["x-alua-ai-kid"] == "inference-test"
    assert b"Bearer" not in raw
    result = svc.redeem(redemption)
    assert svc.db.engine.pool.checkedout() == 0
    assert result["context"]["fingerprint"] == obj.context_fingerprint
    assert "learner_id" not in result["context"] and "attempt_id" not in result["context"]
    with pytest.raises(GatewayError):
        svc.redeem(redemption)
    with svc.db.session() as session:
        ticket = session.get(Ticket, UUID(obj.ticket_id))
        assert ticket.state == "consumed" and ticket.claim_token_digest == sha(
            obj.claim.lease_token.encode()
        )
    with pytest.raises(GatewayError):
        svc.issue(req, obj.claim)
    svc.cleanup()
    with pytest.raises(GatewayError):
        svc.redeem(redemption)


@pytest.mark.parametrize("scope", ["personal", "shared"])
def test_twenty_independent_sessions_one_winner(gateway, scope):
    svc, _, _, _, url, _ = gateway
    _, _, _, redemption = issued(gateway, scope)
    gate = Barrier(20)

    def redeem(_):
        db = Database(url, pool_size=1, max_overflow=0)
        try:
            gate.wait(timeout=10)
            try:
                TicketService(db, settings()).redeem(redemption)
                return True
            except GatewayError:
                return False
        finally:
            db.engine.dispose()

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(redeem, range(20)))
    assert results.count(True) == 1


def process_redeem(url, redemption, binding, gate, queue):
    # Processes reconstruct only the explicitly synthetic test context; SQL remains real.
    gateway_module.authoritative = lambda *_: binding
    db = Database(url, pool_size=1, max_overflow=0)
    try:
        gate.wait(timeout=15)
        try:
            TicketService(db, settings()).redeem(Redemption.model_validate(redemption))
            queue.put(True)
        except GatewayError:
            queue.put(False)
    finally:
        db.engine.dispose()


def test_independent_processes(gateway):
    svc, req, _, _, url, _ = gateway
    _, _, _, redemption = issued(gateway)
    binding = gateway_module.authoritative(svc.db, req, "personal")
    ctx = multiprocessing.get_context("spawn")
    gate = ctx.Barrier(4)
    queue = ctx.Queue()
    processes = [
        ctx.Process(
            target=process_redeem, args=(url, redemption.model_dump(), binding, gate, queue)
        )
        for _ in range(4)
    ]
    for process in processes:
        process.start()
    results = [queue.get(timeout=25) for _ in processes]
    for process in processes:
        process.join(timeout=10)
        assert process.exitcode == 0
    assert results.count(True) == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("owner", "other"),
        ("attempt_id", str(uuid4())),
        ("question_id", "other"),
        ("input_hash", "e" * 64),
        ("context_fingerprint", "e" * 64),
        ("context_digest", "e" * 64),
        ("module", "listening"),
        ("scope", "shared"),
        ("claim_fence", 2),
        ("claim_token", str(uuid4())),
        ("body_hash", "e" * 64),
    ],
)
def test_redemption_binding_rejected(gateway, field, value):
    svc, *_ = gateway
    obj, _, _, redemption = issued(gateway)
    data = redemption.model_dump()
    if field == "body_hash":
        data["inference_body_sha256"] = value
    elif field == "claim_fence":
        data["inference"]["claim"]["fence"] = value
    elif field == "claim_token":
        data["inference"]["claim"]["lease_token"] = value
    elif field == "module":
        data["inference"][field] = value
        data["inference"]["question_id"] = "1"
    elif field == "scope":
        data["inference"][field] = value
        data["inference"]["claim"].update(kind="shared", identity="a" * 64)
        data["inference"]["source_digest"] = "a" * 64
    else:
        data["inference"][field] = value
    from app.core.exceptions import AluaError

    with pytest.raises((GatewayError, AluaError, StopIteration)):
        svc.redeem(Redemption.model_validate(data))
    with svc.db.session() as session:
        assert session.get(Ticket, UUID(obj.ticket_id)).state == "issued"


@pytest.mark.parametrize("scope", ["personal", "shared"])
@pytest.mark.parametrize("kind", ["stale", "expired", "revoked", "unknown"])
def test_claim_or_ticket_invalid(gateway, scope, kind):
    svc, *_ = gateway
    obj, _, _, redemption = issued(gateway, scope)
    with svc.db.session() as session:
        if kind == "stale":
            table = "shared_ai_review_jobs" if scope == "shared" else "personal_ai_review_jobs"
            col = "cache_key" if scope == "shared" else "id"
            session.execute(
                text(f"UPDATE {table} SET fence=fence+1 WHERE {col}=:id"),
                {"id": obj.claim.identity},
            )
        if kind == "expired":
            session.execute(
                text(
                    "UPDATE ai_inference_tickets SET issued_at=issued_at-interval '20 seconds', "
                    "expires_at=issued_at-interval '5 seconds' WHERE id=:id"
                ),
                {"id": UUID(obj.ticket_id)},
            )
    if kind == "revoked":
        assert svc.revoke(obj)
    if kind == "unknown":
        redemption.inference.ticket_id = str(uuid4())
    with pytest.raises(GatewayError):
        svc.redeem(redemption)


@pytest.mark.parametrize("scope", ["personal", "shared"])
def test_expired_claim_cannot_issue_or_redeem(gateway, scope):
    svc, req, *_ = gateway
    obj, _, _, redemption = issued(gateway, scope)
    table = "shared_ai_review_jobs" if scope == "shared" else "personal_ai_review_jobs"
    col = "cache_key" if scope == "shared" else "id"
    with svc.db.session() as session:
        session.execute(
            text(
                f"UPDATE {table} SET updated_at=created_at, "
                f"lease_expires_at=created_at+interval '1 microsecond' WHERE {col}=:id"
            ),
            {"id": obj.claim.identity},
        )
    with pytest.raises(GatewayError):
        svc.issue(req, obj.claim)
    with pytest.raises(GatewayError):
        svc.redeem(redemption)


@pytest.mark.parametrize(
    "correct,reason", [(True, None), (None, None), (False, "source_unavailable")]
)
def test_non_generating_context_cannot_issue(gateway, correct, reason):
    svc, req, ctx, *_ = gateway
    claim = svc.personal_claim(req)
    if reason:
        ctx["unavailable_reason"] = reason
    else:
        with svc.db.session() as session:
            row = session.get(ReadingAttemptRow, req.attempt_id)
            result = copy.deepcopy(row.result)
            result["positions"][0]["is_correct"] = correct
            row.result = result
    with pytest.raises(GatewayError):
        svc.issue(req, claim)


def test_rollback_never_falsely_consumes(gateway):
    svc, *_ = gateway
    obj, _, _, redemption = issued(gateway)

    def fail(session):
        raise RuntimeError("synthetic commit failure")

    from sqlalchemy.orm import Session

    event.listen(Session, "before_commit", fail)
    try:
        with pytest.raises(RuntimeError):
            svc.redeem(redemption)
    finally:
        event.remove(Session, "before_commit", fail)
    with svc.db.session() as session:
        assert session.get(Ticket, UUID(obj.ticket_id)).state == "issued"
    svc.redeem(redemption)


def test_claim_lock_timeout_and_revoke_order(gateway):
    svc, _, _, _, url, _ = gateway
    obj, _, _, redemption = issued(gateway)
    other = Database(url, pool_size=1, max_overflow=0)
    with svc.db.session() as session:
        session.scalar(
            select(PersonalJob).where(PersonalJob.id == UUID(obj.claim.identity)).with_for_update()
        )
        from sqlalchemy.exc import OperationalError

        with pytest.raises(OperationalError):
            TicketService(other, settings()).redeem(redemption)
    other.engine.dispose()
    assert svc.revoke(obj)
    with pytest.raises(GatewayError):
        svc.redeem(redemption)


def test_new_generation_fence_and_defaults(gateway):
    svc, req, *_ = gateway
    obj, _, _, _ = issued(gateway)
    with svc.db.session() as session:
        job = session.get(PersonalJob, UUID(obj.claim.identity))
        job.fence += 1
        job.lease_token = uuid4()
        claim = Claim(
            kind="personal", identity=str(job.id), fence=job.fence, lease_token=str(job.lease_token)
        )
    new, _ = svc.issue(req, claim)
    assert parse(new).ticket_id != obj.ticket_id
    with pytest.raises(GatewayError):
        TicketService(svc.db, Settings(_env_file=None)).issue(req, claim)


def test_migration_roundtrip_preserves_attempts(gateway):
    from alembic import command

    svc, req, _, _, _, cfg = gateway
    command.downgrade(cfg, "20261117_0013")
    with svc.db.session() as session:
        assert session.get(ReadingAttemptRow, req.attempt_id) is not None
    command.upgrade(cfg, "head")
    assert "ai_inference_tickets" in inspect(svc.db.engine).get_table_names()


def test_concurrent_issue_redeem_revoke_and_invalidation(gateway):
    svc, req, _, key, url, _ = gateway
    obj, _, _, redemption = issued(gateway, "shared")
    gate = Barrier(4)

    def operation(kind):
        db = Database(url, pool_size=1, max_overflow=0)
        local = TicketService(db, settings())
        try:
            gate.wait(timeout=10)
            try:
                if kind == "issue":
                    local.issue(req, obj.claim)
                elif kind == "redeem":
                    local.redeem(redemption)
                elif kind == "revoke":
                    local.revoke(obj)
                else:
                    SharedReviewRepository(db).invalidate(key)
            except GatewayError:
                pass
        finally:
            db.engine.dispose()

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(operation, ["issue", "redeem", "revoke", "invalidate"]))
    with svc.db.session() as session:
        assert session.get(Ticket, UUID(obj.ticket_id)).state in {"issued", "consumed", "revoked"}
    with pytest.raises(GatewayError):
        svc.redeem(redemption)


def test_changed_authoritative_source_does_not_consume(gateway):
    svc, _, context, *_ = gateway
    obj, _, _, redemption = issued(gateway)
    context["blocks"][0]["text"] += " Changed source version."
    with pytest.raises(GatewayError):
        svc.redeem(redemption)
    with svc.db.session() as session:
        assert session.get(Ticket, UUID(obj.ticket_id)).state == "issued"


def test_shortened_admission_deadline_invalidates_ticket(gateway):
    svc, *_ = gateway
    obj, _, _, redemption = issued(gateway)
    with svc.db.session() as session:
        job = session.get(PersonalJob, UUID(obj.claim.identity))
        job.lease_expires_at -= timedelta(seconds=10)
    with pytest.raises(GatewayError):
        svc.redeem(redemption)


@pytest.mark.parametrize(
    "field,value", [("state", "consumed"), ("input_hash", "x"), ("source_digest", "a" * 64)]
)
def test_postgres_ticket_constraints(gateway, field, value):
    from sqlalchemy.exc import IntegrityError

    svc, *_ = gateway
    obj, _, _, _ = issued(gateway)
    with pytest.raises(IntegrityError), svc.db.session() as session:
        ticket = session.get(Ticket, UUID(obj.ticket_id))
        setattr(ticket, field, value)
        session.flush()
