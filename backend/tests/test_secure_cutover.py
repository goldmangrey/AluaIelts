"""Stage 5.4 real PostgreSQL, actual signed HTTP and server-side release policy tests."""

# ruff: noqa: F811
import json
import multiprocessing
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, inspect, select, text
from test_household_bootstrap import postgres_url, system  # noqa: F401
from test_listening import listening  # noqa: F401
from test_secure_reviews import (
    counts,
    listening_attempt,
    reading_attempt,
    signed_worker,
    small_pool,
)

from app.core.config import Settings, get_settings
from app.core.exceptions import AluaError
from app.db.database import Database
from app.modules.practice.ai_gateway.budget import Reservation, reserve
from app.modules.practice.ai_gateway.diagnostics import observe
from app.modules.practice.ai_gateway.models import Ticket
from app.modules.practice.ai_gateway.protocol import Claim
from app.modules.practice.review_orchestrator import ReviewRequest


def quota(monkeypatch, **changes):
    s = get_settings()
    values = dict(
        ai_review_profile="SECURE_ENFORCED",
        ai_review_quota_mode="enforce",
        ai_review_quota_window_seconds=60,
    )
    values.update(changes)
    for k, v in values.items():
        monkeypatch.setattr(s, k, v)
    return s


@pytest.mark.parametrize("module", ["reading", "listening"])
def test_enforced_quota_saved_hit_zero_reservation(
    system, listening, monkeypatch, tmp_path, module
):
    db, client, _ = system
    if module == "reading":
        _, h, path, *_ = reading_attempt(client)
    else:
        db, client, _, h, path, *_ = listening_attempt(listening, monkeypatch, tmp_path)
    small_pool(db)
    with signed_worker(db, monkeypatch, tmp_path):
        quota(monkeypatch, ai_review_quota_global_limit=1)
        assert client.post(path, headers=h).status_code == 200
        assert client.post(path, headers=h).status_code == 200
        with db.session() as session:
            assert session.scalar(select(func.count()).select_from(Reservation)) == 1
            reservation = session.scalar(select(Reservation))
            assert reservation.released_at is not None
        assert counts(db) == (1, 1)


@pytest.mark.parametrize("gateway,issuance", [(False, False), (False, True), (True, False)])
def test_enforced_invalid_flags_never_unsigned(system, monkeypatch, tmp_path, gateway, issuance):
    db, client, _ = system
    _, h, path, *_ = reading_attempt(client)
    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        quota(monkeypatch)
        monkeypatch.setattr(get_settings(), "internal_ai_gateway_enabled", gateway)
        monkeypatch.setattr(get_settings(), "ai_inference_ticket_issuance_enabled", issuance)
        assert client.post(path, headers=h).status_code == 503
        assert counts(db) == (0, 0)


@pytest.mark.parametrize("profile", ["SECURE_ENFORCED", "SECURE_DEGRADED"])
def test_cached_reads_missing_configuration(system, monkeypatch, tmp_path, profile):
    db, client, _ = system
    _, h, path, *_ = reading_attempt(client)
    with signed_worker(db, monkeypatch, tmp_path):
        assert client.post(path, headers=h).status_code == 200
        quota(monkeypatch, ai_review_profile=profile)
        monkeypatch.setattr(get_settings(), "internal_ai_gateway_enabled", False)
        monkeypatch.setattr(get_settings(), "ai_gateway_inference_keys", "")
        assert client.post(path, headers=h).status_code == 200
        assert counts(db) == (1, 1)


@pytest.mark.parametrize("fault", ["missing_key", "unknown_kid", "quota_schema", "degraded"])
def test_config_failures_zero_ticket(system, monkeypatch, tmp_path, fault):
    db, client, _ = system
    _, h, path, *_ = reading_attempt(client)
    with signed_worker(db, monkeypatch, tmp_path):
        quota(monkeypatch)
        if fault == "missing_key":
            monkeypatch.setattr(get_settings(), "ai_gateway_inference_keys", "")
        if fault == "unknown_kid":
            monkeypatch.setattr(get_settings(), "ai_gateway_inference_kid", "unknown")
        if fault == "degraded":
            monkeypatch.setattr(get_settings(), "ai_review_profile", "SECURE_DEGRADED")
        if fault == "quota_schema":
            with db.session() as session:
                session.execute(text("DROP TABLE ai_review_quota_gate"))
        assert client.post(path, headers=h).status_code == 503
        assert counts(db) == (0, 0)


def reserve_one(db, settings, owner="fixture"):
    try:
        with db.session() as session:
            now = session.scalar(select(func.clock_timestamp()))
            request = ReviewRequest("reading", owner, str(uuid4()), "q1")
            claim = Claim(kind="personal", identity=str(uuid4()), fence=1, lease_token=str(uuid4()))
            reserve(session, settings, request, claim, uuid4(), now + timedelta(seconds=20))
        return 200
    except AluaError as exc:
        assert exc.headers and int(exc.headers["Retry-After"]) > 0
        return exc.status_code


@pytest.mark.parametrize(
    "dimension", ["global_limit", "learner_limit", "global_concurrency", "learner_concurrency"]
)
def test_twenty_quota_reservations_atomic(system, monkeypatch, dimension):
    db, _, _ = system
    s = quota(monkeypatch, **{"ai_review_quota_" + dimension: 3})
    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(lambda _: reserve_one(db, s), range(20)))
    assert results.count(200) == 3 and results.count(429) == 17
    with db.session() as session:
        assert session.scalar(select(func.count()).select_from(Reservation)) == 3


def process_reserve(url, gate, queue):
    db = Database(url, pool_size=1, max_overflow=0)
    s = Settings(_env_file=None, ai_review_quota_mode="enforce", ai_review_quota_global_limit=2)
    gate.wait(timeout=20)
    try:
        queue.put(reserve_one(db, s))
    finally:
        db.engine.dispose()


def test_process_quota_global_atomic(system):
    db, _, _ = system
    ctx = multiprocessing.get_context("spawn")
    gate = ctx.Barrier(4)
    queue = ctx.Queue()
    children = [
        ctx.Process(target=process_reserve, args=(str(db.engine.url), gate, queue))
        for _ in range(4)
    ]
    for p in children:
        p.start()
    results = [queue.get(timeout=30) for _ in children]
    for p in children:
        p.join(timeout=10)
        assert p.exitcode == 0
    assert sorted(results) == [200, 200, 429, 429]


def test_observe_mode_and_expired_slot(system, monkeypatch):
    db, _, _ = system
    s = quota(monkeypatch, ai_review_quota_mode="observe", ai_review_quota_global_concurrency=1)
    assert reserve_one(db, s) == reserve_one(db, s) == 200
    monkeypatch.setattr(s, "ai_review_quota_mode", "enforce")
    assert reserve_one(db, s) == 429
    with db.session() as session:
        session.execute(
            text(
                "UPDATE ai_review_budget_reservations "
                "SET admitted_at=now()-interval '2 minutes',"
                "active_until=now()-interval '1 second'"
            )
        )
    assert reserve_one(db, s) == 200


def test_quota_rejection_no_ticket_and_retry_header(system, monkeypatch, tmp_path):
    db, client, _ = system
    _, h, path, *_ = reading_attempt(client)
    with signed_worker(db, monkeypatch, tmp_path):
        s = quota(monkeypatch, ai_review_quota_global_limit=1)
        assert reserve_one(db, s) == 200
        response = client.post(path, headers=h)
        assert response.status_code == 429 and int(response.headers["Retry-After"]) > 0
        assert counts(db) == (0, 0)


def test_unknown_no_refund_readonly_diagnostic(system, monkeypatch, tmp_path):
    db, client, _ = system
    _, h, path, *_ = reading_attempt(client)
    with signed_worker(db, monkeypatch, tmp_path, mode="lost"):
        quota(monkeypatch, ai_review_quota_global_limit=1)
        assert client.post(path, headers=h).status_code == 503
        snapshot = observe(db)
        assert len(snapshot) == 1 and snapshot[0]["consumed"] and snapshot[0]["operator_review"]
        assert not snapshot[0]["safe_recovery"]
        assert not any(
            word in json.dumps(snapshot) for word in ["user_answer", "lease_token", "signature"]
        )
        assert client.post(path, headers=h).status_code == 503
        with db.session() as session:
            assert session.scalar(select(Reservation)).released_at is None
            assert session.scalar(select(Ticket)).state == "consumed"
        assert counts(db) == (1, 0)


def test_migration_shape_and_single_head(system):
    db, _, _ = system
    inspector = inspect(db.engine)
    assert "ai_review_budget_reservations" in inspector.get_table_names()
    with db.session() as session:
        assert session.scalar(text("SELECT version_num FROM alembic_version")) == "20261222_0017"
        assert session.scalar(text("SELECT count(*) FROM ai_review_quota_gate")) == 1


@pytest.mark.parametrize("module", ["reading", "listening"])
def test_twenty_shared_quota_one_generation(system, listening, monkeypatch, tmp_path, module):
    from test_ai_gateway_http import stats
    from test_secure_reviews import listening_attempt

    db, client, _ = system
    if module == "reading":
        _, h, path, *_ = reading_attempt(client, qid="cambridge-04-test-01-q-01", answer="")
    else:
        db, client, _, h, path, *_ = listening_attempt(
            listening, monkeypatch, tmp_path, shared=True, answer=""
        )
    with signed_worker(db, monkeypatch, tmp_path, delay=350) as (worker, _):
        s = quota(monkeypatch, ai_review_quota_global_limit=1)
        monkeypatch.setattr(s, "shared_ai_review_enabled", True)
        monkeypatch.setattr(s, "shared_ai_review_write_enabled", True)
        monkeypatch.setattr(s, "shared_ai_review_canary_percent", 100)
        with ThreadPoolExecutor(max_workers=20) as pool:
            responses = list(pool.map(lambda _: client.post(path, headers=h), range(20)))
        assert any(r.status_code == 200 for r in responses)
        assert all(r.status_code in {200, 429, 503} for r in responses)
        assert stats(worker)["routerEntries"] == 1 and counts(db) == (1, 1)
        with db.session() as session:
            assert session.scalar(select(func.count()).select_from(Reservation)) == 1
            assert session.scalar(select(Reservation)).released_at is not None


@pytest.mark.parametrize("module", ["reading", "listening"])
def test_shared_cache_hit_does_not_reserve(system, listening, monkeypatch, tmp_path, module):
    from test_secure_reviews import test_signed_shared_two_users_one_generation

    quota(monkeypatch, ai_review_quota_global_limit=1)
    test_signed_shared_two_users_one_generation(system, listening, monkeypatch, tmp_path, module)
    db = system[0]
    with db.session() as session:
        assert session.scalar(select(func.count()).select_from(Reservation)) == 1


def test_window_reset_and_reservation_rollback(system, monkeypatch):
    db, _, _ = system
    s = quota(monkeypatch, ai_review_quota_global_limit=1)
    assert reserve_one(db, s) == 200
    assert reserve_one(db, s) == 429
    with db.session() as session:
        session.execute(
            text("UPDATE ai_review_budget_reservations SET admitted_at=now()-interval '2 minutes'")
        )
    assert reserve_one(db, s) == 200
    monkeypatch.setattr(s, "ai_review_quota_global_limit", 10)
    before = None
    with db.session() as session:
        before = session.scalar(select(func.count()).select_from(Reservation))
    with pytest.raises(RuntimeError):
        with db.session() as session:
            now = session.scalar(select(func.clock_timestamp()))
            reserve(
                session,
                s,
                ReviewRequest("reading", "fixture", str(uuid4()), "q1"),
                Claim(kind="personal", identity=str(uuid4()), fence=1, lease_token=str(uuid4())),
                uuid4(),
                now + timedelta(seconds=20),
            )
            session.flush()
            raise RuntimeError("Injected ticket transaction failure")
    with db.session() as session:
        assert session.scalar(select(func.count()).select_from(Reservation)) == before


def test_safe_info_logging_enabled(system, monkeypatch, tmp_path, caplog):
    import logging

    db, client, _ = system
    _, h, path, *_ = reading_attempt(client)
    caplog.set_level(logging.INFO)
    # Alembic fileConfig disables already-imported app loggers in this in-process fixture.
    for name in list(logging.Logger.manager.loggerDict):
        if name.startswith("app.modules.practice"):
            monkeypatch.setattr(logging.getLogger(name), "disabled", False)
    with signed_worker(db, monkeypatch, tmp_path):
        quota(monkeypatch, ai_review_quota_global_limit=2)
        assert client.post(path, headers=h).status_code == 200
        events = [r.message for r in caplog.records]
        assert "ai_review.quota_reserved" in events
        assert "ai_review.ticket_issued" in events
        assert any("ai_review.personal_saved" in event for event in events)


@pytest.mark.parametrize("module", ["reading", "listening"])
def test_readonly_diagnostic_validates_private_recovery(
    system, listening, monkeypatch, tmp_path, module
):
    from sqlalchemy.exc import OperationalError

    from app.modules.practice.ai_gateway.admission import PersonalAdmission

    db, client, _ = system
    if module == "reading":
        _, h, path, *_ = reading_attempt(client)
    else:
        db, client, _, h, path, *_ = listening_attempt(listening, monkeypatch, tmp_path)
    original = PersonalAdmission.complete
    with signed_worker(db, monkeypatch, tmp_path):

        def fail(*args, **kwargs):
            raise OperationalError("Injected completion failure", {}, None)

        monkeypatch.setattr(PersonalAdmission, "complete", fail)
        assert client.post(path, headers=h).status_code == 503
        before = counts(db)
        result = observe(db)
        assert result[0]["source_current"] and result[0]["validated_private_result"]
        assert result[0]["safe_recovery"] and not result[0]["operator_review"]
        assert counts(db) == before == (1, 0)
        monkeypatch.setattr(PersonalAdmission, "complete", original)
        assert client.post(path, headers=h).status_code == 200
        assert counts(db) == (1, 1)


def test_shared_read_only_miss_falls_back_to_personal_signed_gateway(
    system, listening, monkeypatch, tmp_path
):
    from concurrent.futures import ThreadPoolExecutor

    from test_ai_gateway_http import stats

    from app.modules.practice.shared_review_models import SharedAIReviewRow
    from app.modules.practice.shared_reviews import SharedReviewRepository

    db, client, _ = system
    _, h, path, *_ = reading_attempt(client)
    small_pool(db)
    with signed_worker(db, monkeypatch, tmp_path) as (worker, _):
        s = quota(
            monkeypatch,
            ai_review_quota_mode="off",
            shared_ai_review_enabled=True,
            shared_ai_review_write_enabled=False,
            shared_ai_review_canary_percent=100,
        )
        # 1. Shared read-only MISS -> falls back to personal signed generation, zero shared writes.
        # 2. Concurrent identical misses -> personal single-flight (1 ticket / 1 router entry).
        with ThreadPoolExecutor(max_workers=5) as pool:
            responses = list(pool.map(lambda _: client.post(path, headers=h), range(5)))
        assert any(r.status_code == 200 for r in responses), [r.text for r in responses]
        assert all(r.status_code in {200, 429, 503} for r in responses)
        assert counts(db) == (1, 1)
        assert stats(worker)["routerEntries"] == 1
        with db.session() as session:
            assert session.scalar(select(func.count()).select_from(SharedAIReviewRow)) == 0
            assert session.scalar(select(Ticket.scope)) == "personal"

        # 3. Seed one shared entry with write_enabled=True, then test shared read-only HIT.
        monkeypatch.setattr(s, "shared_ai_review_write_enabled", True)
        _, h2, path2, *_ = reading_attempt(
            client, alias="wife", qid="cambridge-04-test-01-q-01", answer=""
        )
        assert client.post(path2, headers=h2).status_code == 200
        assert counts(db) == (2, 2)
        monkeypatch.setattr(s, "shared_ai_review_write_enabled", False)
        _, h3, path3, *_ = reading_attempt(
            client, alias="husband", qid="cambridge-04-test-01-q-01", answer=""
        )
        r_hit = client.post(path3, headers=h3)
        assert r_hit.status_code == 200 and r_hit.json()["cached"] is True
        assert counts(db) == (2, 3)
        assert stats(worker)["routerEntries"] == 2

        # 4. SECURE_DEGRADED with shared read-only -> zero new generation on miss.
        _, h4, path4, *_ = reading_attempt(
            client, alias="husband", qid="cambridge-04-test-01-q-02", answer=""
        )
        monkeypatch.setattr(s, "ai_review_profile", "SECURE_DEGRADED")
        assert client.post(path4, headers=h4).status_code == 503
        assert counts(db) == (2, 3)

        # 5. Shared DB error -> no unsafe fallback to personal generation.
        monkeypatch.setattr(s, "ai_review_profile", "SECURE_ENFORCED")

        def broken_lookup(self, key):
            from sqlalchemy.exc import OperationalError

            raise OperationalError("Injected shared lookup failure", {}, None)

        monkeypatch.setattr(SharedReviewRepository, "lookup", broken_lookup)
        assert client.post(path4, headers=h4).status_code == 503
        assert counts(db) == (2, 3)


def test_shared_read_only_listening_unsupported_stays_personal(
    system, listening, monkeypatch, tmp_path
):
    db, client, _, h, path, *_ = listening_attempt(listening, monkeypatch, tmp_path)
    small_pool(db)
    with signed_worker(db, monkeypatch, tmp_path):
        quota(
            monkeypatch,
            ai_review_quota_mode="off",
            shared_ai_review_enabled=True,
            shared_ai_review_write_enabled=False,
            shared_ai_review_canary_percent=100,
        )
        res = client.post(path, headers=h)
        assert res.status_code == 200
        assert counts(db) == (1, 1)
        with db.session() as session:
            assert session.scalar(select(Ticket.scope)) == "personal"


def test_budget_unreleased_partial_index_and_settle(system, monkeypatch):
    from datetime import UTC, datetime

    from app.modules.practice.ai_gateway.budget import settle

    db, _, _ = system
    quota(monkeypatch)
    with db.session() as session:
        indexes = {
            idx["name"]
            for idx in inspect(session.connection()).get_indexes(
                "ai_review_budget_reservations"
            )
        }
        assert "ix_ai_budget_unreleased" in indexes
        now = datetime.now(UTC)
        # Seed 2000 released rows + 1 unreleased target row so planner uses partial index.
        session.execute(
            text(
                "INSERT INTO ai_review_budget_reservations "
                "(ticket_id, scope, claim_identity, fence, module, owner, "
                "admitted_at, active_until, released_at) "
                "SELECT gen_random_uuid(), 'personal', :cid, g, 'reading', 'u1', "
                ":now, :until, :now FROM generate_series(1, 2000) AS g"
            ),
            {"cid": str(uuid4()), "now": now, "until": now + timedelta(seconds=30)},
        )
        target_cid = str(uuid4())
        session.execute(
            text(
                "INSERT INTO ai_review_budget_reservations "
                "(ticket_id, scope, claim_identity, fence, module, owner, "
                "admitted_at, active_until, released_at) "
                "VALUES (gen_random_uuid(), 'personal', :cid, 1, 'reading', 'u1', "
                ":now, :until, NULL)"
            ),
            {"cid": target_cid, "now": now, "until": now + timedelta(seconds=30)},
        )
    with db.session() as session:
        session.execute(text("ANALYZE ai_review_budget_reservations"))
        plan = (
            session.execute(
                text(
                    "EXPLAIN (FORMAT TEXT) UPDATE ai_review_budget_reservations "
                    "SET released_at = clock_timestamp() "
                    "WHERE scope = 'personal' AND claim_identity = :cid "
                    "AND fence = 1 AND released_at IS NULL"
                ),
                {"cid": target_cid},
            )
            .scalars()
            .all()
        )
        assert any("ix_ai_budget_unreleased" in line for line in plan), "\n".join(plan)
        settle(session, "personal", target_cid, 1, success=True)
        released = session.scalar(
            select(Reservation.released_at).where(Reservation.claim_identity == target_cid)
        )
        assert released is not None
