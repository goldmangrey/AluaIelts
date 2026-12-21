"""Stage 2: synthetic fixtures, disposable Unix-socket PostgreSQL, no inference."""

import multiprocessing
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from pydantic import ValidationError
from sqlalchemy import event, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_household_bootstrap import postgres_url  # noqa: F401

from alembic import command
from app.core.config import Settings, get_settings
from app.db.database import Database
from app.modules.practice.shared_review_models import SharedAIReviewJobRow as Job
from app.modules.practice.shared_review_models import SharedAIReviewRow as Review
from app.modules.practice.shared_review_models import SharedReviewBase
from app.modules.practice.shared_reviews import (
    EXACT_TEXT_SCHEMA,
    UNANSWERED,
    SharedKey,
    SharedReviewRepository,
    SyntheticValidatedReview,
    build_key,
    key_from_document,
)


def identity(**changes):
    document = {
        "key_schema_version": "shared-review-v1",
        "module": "listening",
        "exam_identity": "synthetic-exam-01",
        "question_identity": "23",
        "question_type": "single_choice",
        "source_digest": "a" * 64,
        "source_provenance": {
            "kind": "synthetic_fixture",
            "fixture_id": "fixture-01",
            "digest": "a" * 64,
        },
        "question_context_digest": "b" * 64,
        "grading_key_digest": "c" * 64,
        "grading_policy_version": "grading-v1",
        "category": "INCORRECT",
        "answer_representation": "B",
        "accepted_variant": None,
        "group_context_digest": None,
        "language": "ru",
        "prompt_version": "prompt-v1",
        "validation_version": "validator-v1",
        "response_schema_version": "response-v1",
        "model_policy_version": "models-v1",
    }
    return document | changes


def artifact(key=None):
    doc = (key or build_key(identity())).document
    return SyntheticValidatedReview(
        validation_scope="synthetic_fixture",
        source_digest=doc["source_digest"],
        fixture_id=doc["source_provenance"]["fixture_id"],
        validation_version=doc["validation_version"],
        raw_review={"explanation": "Synthetic only"},
        evidence_provenance={"fixture_anchor": "segment-01"},
        generation_metadata={"provider": "synthetic", "model": "fixture"},
    )


@pytest.fixture
def database(postgres_url, monkeypatch):  # noqa: F811
    # Never inspect/use the application's configured URL, including backend/.env.
    assert "host=/tmp/alua-pg-" in postgres_url
    monkeypatch.setenv("DATABASE_URL", postgres_url)
    get_settings.cache_clear()
    db = Database(postgres_url, pool_size=1, max_overflow=0)
    with db.engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    command.upgrade(cfg, "head")
    try:
        yield db, cfg, postgres_url
    finally:
        db.engine.dispose()
        get_settings.cache_clear()


def expire(db, key):
    # Deterministic DB-controlled expiry; no sleeps or application clock manipulation.
    with db.session() as session:
        session.execute(
            text(
                "UPDATE shared_ai_review_jobs SET updated_at=created_at, "
                "lease_expires_at=created_at + interval '1 microsecond' "
                "WHERE cache_key=:key"
            ),
            {"key": key.cache_key},
        )


def allow_retry(db, key):
    with db.session() as session:
        session.execute(
            text("UPDATE shared_ai_review_jobs SET next_retry_at=updated_at WHERE cache_key=:key"),
            {"key": key.cache_key},
        )


def test_key_is_canonical_nonpersonal_and_immutable():
    doc = identity()
    key = build_key(doc)
    assert key == build_key(dict(reversed(list(doc.items()))))
    other_user_request = {"uid": "different-user", "attempt_id": str(uuid4()), "identity": doc}
    assert key == build_key(other_user_request["identity"])
    assert len(key.cache_key) == 64
    assert not {"uid", "attempt_id", "email"} & key.document.keys()
    doc["source_provenance"]["digest"] = "f" * 64
    assert key.document["source_provenance"]["digest"] == "a" * 64
    returned = key.document
    returned["module"] = "reading"
    assert key.document["module"] == "listening"


def test_categories_and_exact_accepted_forms_are_distinct():
    keys = [
        build_key(identity(category="INCORRECT")),
        build_key(identity(category="CORRECT", accepted_variant="B")),
        build_key(identity(category="UNANSWERED", answer_representation=UNANSWERED)),
    ]
    assert len({k.cache_key for k in keys}) == 3
    assert build_key(identity(answer_representation="D")) != keys[0]
    variants = [
        build_key(
            identity(
                question_type="short_answer",
                category="CORRECT",
                answer_representation=v,
                accepted_variant=v,
            )
        )
        for v in ["four", "4", "Four", "four "]
    ]
    assert len({k.cache_key for k in variants}) == 4


def test_canonical_json_preserves_utf8_and_rejects_invalid_lease_budgets(database):
    key = build_key(
        identity(
            category="CORRECT",
            question_type="short_answer",
            answer_representation="£4",
            accepted_variant="£4",
        )
    )
    assert "£4" in key.canonical_document and "\\u00a3" not in key.canonical_document
    db, _, _ = database
    repo = SharedReviewRepository(db)
    for duration in [0, 301, True, 1.5]:
        with pytest.raises(ValueError):
            repo.claim(key, lease_seconds=duration)
    claim = repo.claim(key)
    for duration in [0, 301, True]:
        with pytest.raises(ValueError):
            repo.renew(claim.lease, lease_seconds=duration)


@pytest.mark.parametrize(
    "field,value",
    [
        ("module", "reading"),
        ("question_identity", "24"),
        ("exam_identity", "synthetic-exam-02"),
        ("prompt_version", "v2"),
        ("validation_version", "v2"),
        ("response_schema_version", "v2"),
        ("model_policy_version", "v2"),
        ("question_context_digest", "d" * 64),
        ("grading_key_digest", "d" * 64),
        ("grading_policy_version", "v2"),
        ("language", "en"),
    ],
)
def test_key_includes_all_dependencies(field, value):
    assert build_key(identity(**{field: value})) != build_key(identity())


def test_changed_trustworthy_source_is_distinct():
    doc = identity(source_digest="d" * 64)
    doc["source_provenance"]["digest"] = "d" * 64
    assert build_key(doc) != build_key(identity())


@pytest.mark.parametrize(
    "change",
    [
        {"uid": "private"},
        {"attempt_id": str(uuid4())},
        {"timestamp": 1},
        {"email": "x@y.test"},
        {"question_identity": 23},
        {"source_digest": "invalid"},
        {"language": ""},
        {"question_type": "matching_headings"},
        {"question_type": "multiple_choice_multiple"},
        {"question_type": "map_labelling"},
        {"question_type": "composite"},
        {"group_context_digest": "d" * 64},
        {"question_type": "short_answer"},
        {"category": "UNANSWERED", "answer_representation": "B"},
        {"category": "CORRECT", "accepted_variant": "D"},
        {
            "category": "CORRECT",
            "question_type": "short_answer",
            "answer_representation": " ",
            "accepted_variant": " ",
        },
        {"answer_representation": "b"},
        {"source_provenance": {"kind": "filename_and_size", "digest": "a" * 64}},
        {"source_digest": "d" * 64},
        {"source_provenance": None},
    ],
)
def test_ambiguous_untrusted_or_personal_keys_fail_closed(change):
    with pytest.raises(ValueError):
        build_key(identity(**change))


@pytest.mark.parametrize("field", list(identity()))
def test_missing_identity_fields_are_rejected(field):
    doc = identity()
    del doc[field]
    with pytest.raises(ValueError):
        build_key(doc)


def test_flags_default_off_and_validate():
    settings = Settings(_env_file=None)
    assert not settings.shared_ai_review_enabled
    assert not settings.shared_ai_review_write_enabled
    assert settings.shared_ai_review_canary_percent == 0
    for value in [-1, 101, "not-a-number"]:
        with pytest.raises(ValidationError):
            Settings(_env_file=None, SHARED_AI_REVIEW_CANARY_PERCENT=value)
    for field in ["SHARED_AI_REVIEW_ENABLED", "SHARED_AI_REVIEW_WRITE_ENABLED"]:
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **{field: "not-a-boolean"})


def test_lookup_publication_and_duplicate_claims(database):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    assert repo.lookup(key) is None
    claim = repo.claim(key)
    assert claim.status == "claimed" and claim.lease
    assert db.engine.pool.checkedout() == 0
    # Simulated inference can borrow the sole pool connection after claim returns.
    with db.session() as session:
        assert session.scalar(select(1)) == 1
    assert repo.claim(key).status == "running"
    assert repo.publish(key, claim.lease, artifact(key))
    assert not repo.publish(key, claim.lease, artifact(key))
    assert not repo.fail(claim.lease, "late_error")
    assert repo.claim(key).status == "cached"
    assert repo.lookup(key).raw_review == artifact(key).raw_review
    assert db.engine.pool.checkedout() == 0
    with db.session() as session:
        job = session.get(Job, key.cache_key)
        assert job.status == "completed" and job.lease_token is None


def test_independent_sessions_and_small_pool(database):
    db, _, url = database
    other = Database(url, pool_size=1, max_overflow=0)
    try:
        repos = [SharedReviewRepository(db), SharedReviewRepository(other)]
        gate = Barrier(2)
        key = build_key(identity())

        def claim(repo):
            gate.wait(timeout=10)
            return repo.claim(key)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, repos))
        assert sorted(r.status for r in results) == ["claimed", "running"]
        assert db.engine.pool.checkedout() == other.engine.pool.checkedout() == 0
        # Also serialize callers through a single deliberately constrained pool.
        key2 = build_key(identity(question_identity="24"))
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: repos[0].claim(key2), range(4)))
        assert [r.status for r in results].count("claimed") == 1
    finally:
        other.engine.dispose()


def process_claim(url, document, gate, queue):
    db = Database(url, pool_size=1, max_overflow=0)
    try:
        gate.wait(timeout=15)
        queue.put(SharedReviewRepository(db).claim(key_from_document(document)).status)
    finally:
        db.engine.dispose()


@pytest.mark.parametrize("exact_text", [False, True])
def test_separate_processes_coordinate_on_postgresql(database, exact_text):
    _, _, url = database
    ctx = multiprocessing.get_context("spawn")
    queue, gate = ctx.Queue(), ctx.Barrier(2)
    document = identity()
    if exact_text:
        document.update(
            question_type="note_completion",
            key_schema_version=EXACT_TEXT_SCHEMA,
            answer_representation="hil road",
        )
        document["source_provenance"]["kind"] = "listening_verified_v1"
    workers = [
        ctx.Process(target=process_claim, args=(url, document, gate, queue)) for _ in range(2)
    ]
    try:
        for worker in workers:
            worker.start()
        statuses = [queue.get(timeout=25) for _ in workers]
        for worker in workers:
            worker.join(timeout=10)
            assert worker.exitcode == 0
        assert sorted(statuses) == ["claimed", "running"]
    finally:
        for worker in workers:
            if worker.is_alive():
                worker.terminate()
                worker.join(timeout=5)
        queue.close()


def test_expiry_reclaim_fences_and_renewal(database):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    old = repo.claim(key, lease_seconds=5, overall_seconds=10).lease
    renewed = repo.renew(old, lease_seconds=300)
    assert renewed.expires_at == old.overall_deadline_at
    assert renewed.expires_at >= old.expires_at
    assert not repo.publish(key, replace(old, token=uuid4()), artifact(key))
    assert not repo.publish(key, replace(old, fence=old.fence - 1), artifact(key))
    expire(db, key)
    assert repo.renew(old) is None
    assert not repo.publish(key, old, artifact(key))
    new = repo.claim(key).lease
    assert new.fence > old.fence and new.token != old.token
    assert not repo.fail(old, "stale_error")
    assert not repo.publish(key, old, artifact(key))
    assert repo.publish(key, new, artifact(key))


def test_retry_bounds_and_attempt_exhaustion(database):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    for index in range(repo.MAX_ATTEMPTS):
        claim = repo.claim(key)
        assert claim.status == "claimed"
        assert repo.fail(claim.lease, "provider_timeout", retry_seconds=300)
        if index < repo.MAX_ATTEMPTS - 1:
            assert repo.claim(key).status == "retry_later"
            allow_retry(db, key)
    assert repo.claim(key).status == "exhausted"
    assert repo.lookup(key) is None
    for seconds in [0, 301, True]:
        with pytest.raises(ValueError):
            repo.fail(claim.lease, "timeout", retry_seconds=seconds)
    with pytest.raises(ValueError):
        repo.fail(claim.lease, "raw exception with user data")


def test_crashes_also_respect_max_attempts(database):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    for _ in range(repo.MAX_ATTEMPTS):
        assert repo.claim(key).status == "claimed"
        expire(db, key)
    assert repo.claim(key).status == "exhausted"


def test_publication_failure_rolls_back_result_and_completion(database):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    claim = repo.claim(key)

    def fail_completion(session):
        if session.scalar(select(Job.status).where(Job.cache_key == key.cache_key)) == "completed":
            raise RuntimeError("Synthetic completion failure after result insert")

    event.listen(Session, "before_commit", fail_completion)
    try:
        with pytest.raises(RuntimeError):
            repo.publish(key, claim.lease, artifact(key))
    finally:
        event.remove(Session, "before_commit", fail_completion)
    assert repo.lookup(key) is None
    with db.session() as session:
        assert session.get(Job, key.cache_key).status == "running"
    assert repo.publish(key, claim.lease, artifact(key))


def test_expiry_during_publication_rolls_back_insert(database):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    claim = repo.claim(key)

    def expire_after_insert(session, *_):
        session.execute(
            text(
                "UPDATE shared_ai_review_jobs SET updated_at=created_at, "
                "lease_expires_at=created_at + interval '1 microsecond'"
            )
        )

    event.listen(Session, "after_flush_postexec", expire_after_insert)
    try:
        assert not repo.publish(key, claim.lease, artifact(key))
    finally:
        event.remove(Session, "after_flush_postexec", expire_after_insert)
    assert repo.lookup(key) is None
    assert repo.publish(key, claim.lease, artifact(key))


def test_concurrent_publication_only_one_wins(database):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    claim = repo.claim(key)
    gate = Barrier(2)

    def publish(_):
        gate.wait(timeout=10)
        return repo.publish(key, claim.lease, artifact(key))

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(publish, range(2))) == [False, True]
    with db.session() as session:
        row = session.get(Review, key.cache_key)
        duplicate = {c.name: getattr(row, c.name) for c in Review.__table__.columns}
    with pytest.raises(IntegrityError), db.session() as session:
        session.add(Review(**duplicate))
    assert repo.lookup(key) is not None


def test_invalidation_preserves_history_and_rejects_old_owners(database):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    claim = repo.claim(key)
    assert repo.publish(key, claim.lease, artifact(key))
    before = repo.lookup(key)
    assert repo.invalidate(key)
    assert repo.lookup(key) is None and repo.claim(key).status == "invalidated"
    assert not repo.publish(key, claim.lease, artifact(key))
    with db.session() as session:
        row = session.get(Review, key.cache_key)
        assert row.raw_review == before.raw_review and row.invalidated_at
    key2 = build_key(identity(question_identity="24"))
    pending = repo.claim(key2)
    assert repo.invalidate(key2)
    assert not repo.publish(key2, pending.lease, artifact(key2))
    assert repo.claim(key2).status == "exhausted"


def test_concurrent_publication_and_invalidation_are_serialized(database):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    claim = repo.claim(key)
    gate = Barrier(2)

    def operation(publish):
        gate.wait(timeout=10)
        return repo.publish(key, claim.lease, artifact(key)) if publish else repo.invalidate(key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(operation, [True, False]))
    assert repo.lookup(key) is None
    assert repo.claim(key).status in {"exhausted", "invalidated"}
    assert not repo.fail(claim.lease, "cancelled")


def test_document_and_publication_contract_mismatches(database):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    forged = SharedKey("f" * 64, key.canonical_document)
    for operation in [repo.lookup, repo.claim, repo.invalidate]:
        with pytest.raises(ValueError):
            operation(forged)
    claim = repo.claim(key)
    with pytest.raises(ValueError):
        repo.publish(key, claim.lease, {"raw_review": {}})
    bad = artifact(key).model_copy(update={"source_digest": "f" * 64})
    with pytest.raises(ValueError):
        repo.publish(key, claim.lease, bad)
    bad = artifact(key)
    bad.raw_review["attempt_id"] = "private"
    with pytest.raises(ValueError):
        repo.publish(key, claim.lease, bad)
    assert repo.publish(key, claim.lease, artifact(key))
    with db.session() as session:
        row = session.get(Review, key.cache_key)
        row.key_document = identity(prompt_version="corrupted")
    with pytest.raises(ValueError):
        repo.lookup(key)


@pytest.mark.parametrize(
    "assignment",
    [
        "status='unknown'",
        "fence=0",
        "attempt_count=-1",
        "lease_token=NULL",
        "lease_expires_at=overall_deadline_at + interval '1 second'",
        "next_retry_at=clock_timestamp()",
        "last_error_code='private error'",
        "cache_key='not-a-hash'",
    ],
)
def test_database_constraints_reject_invalid_jobs(database, assignment):
    db, _, _ = database
    key = build_key(identity())
    SharedReviewRepository(db).claim(key)
    with pytest.raises(IntegrityError), db.session() as session:
        session.execute(text(f"UPDATE shared_ai_review_jobs SET {assignment}"))


@pytest.mark.parametrize(
    "assignment",
    [
        "module='unknown'",
        "category='unknown'",
        "source_digest='not-a-digest'",
        "quality_status='validated'",
        "raw_review='[]'",
        "generation_metadata='null'",
        "exam_identity=''",
        "validated_at=created_at - interval '1 second'",
        "invalidated_at=created_at - interval '1 second'",
        "raw_review=NULL",
    ],
)
def test_database_constraints_reject_invalid_results(database, assignment):
    db, _, _ = database
    repo, key = SharedReviewRepository(db), build_key(identity())
    claim = repo.claim(key)
    assert repo.publish(key, claim.lease, artifact(key))
    with pytest.raises(IntegrityError), db.session() as session:
        session.execute(text(f"UPDATE shared_ai_reviews SET {assignment}"))


def test_legacy_personal_flow_without_shared_tables(database):
    from types import SimpleNamespace

    from app.modules.practice.reviews import read_saved_reviews, saved_review

    db, cfg, _ = database
    command.downgrade(cfg, "20261115_0011")
    with db.session() as session:
        session.execute(
            text(
                "INSERT INTO learner_profiles "
                "(learner_id,display_name,created_at,updated_at,payload) "
                "VALUES ('personal-fixture','Fixture',now(),now(),'{}')"
            )
        )
        session.execute(
            text(
                "INSERT INTO listening_attempts "
                "(id,learner_id,exam_id,status,version,snapshot,answers,state,result,"
                "started_at,updated_at,submitted_at) VALUES "
                "('personal-attempt','personal-fixture','fixture','submitted',1,"
                "'{}','{}','{}',CAST(:result AS jsonb),now(),now(),now())"
            ),
            {"result": '{"synthetic":true}'},
        )
    calls = []
    response = {
        "what_happened": "Synthetic",
        "why": "Synthetic",
        "next_time": "Synthetic",
        "evidence": {"available": True},
        "cached": False,
    }

    def generate():
        calls.append(1)
        return response

    service = SimpleNamespace(db=db)
    first = saved_review(
        service, "listening", "personal-fixture", "personal-attempt", 1, generate, "legacy-v1"
    )
    second = saved_review(
        service, "listening", "personal-fixture", "personal-attempt", 1, generate, "changed-prompt"
    )
    assert first.keys() == response.keys() | {"saved_review_id"}
    assert second == first | {"cached": True}
    assert calls == [1]
    # Existing read helper resolves the same isolated test DB, never the configured DB.
    from unittest.mock import patch

    with patch("app.db.database.get_database", return_value=db):
        assert read_saved_reviews("listening", "personal-fixture", "personal-attempt") == {
            "questions": ["1"]
        }
        assert read_saved_reviews("listening", "personal-fixture", "personal-attempt", "1") == {
            "response": response | {"cached": True}
        }
    assert "shared_ai_reviews" not in inspect(db.engine).get_table_names()


def test_additive_migration_roundtrip_and_metadata(database):
    db, cfg, _ = database
    # A synthetic personal row is preserved byte-for-byte through downgrade/re-upgrade.
    with db.session() as session:
        session.execute(
            text(
                "INSERT INTO learner_profiles "
                "(learner_id,display_name,created_at,updated_at,payload) "
                "VALUES ('legacy-fixture','Fixture',now(),now(),'{}')"
            )
        )
        session.execute(
            text(
                "INSERT INTO practice_saved_reviews "
                "(id,owner,module,attempt_id,question_id,input_hash,review_type,"
                "response,generation,created_at) VALUES "
                "('legacy-review','legacy-fixture','reading','legacy-attempt','q1',"
                ":hash,'question_explanation',CAST(:response AS jsonb),'{}',now())"
            ),
            {"hash": "d" * 64, "response": '{"legacy":true}'},
        )
        before = session.execute(text("SELECT * FROM practice_saved_reviews")).mappings().all()
    original_tables = set(inspect(db.engine).get_table_names()) - {
        "shared_ai_reviews",
        "shared_ai_review_jobs",
        # Stage 5.2 adds independent tables after the Stage 2 migration boundary.
        "ai_inference_tickets",
        "personal_ai_review_jobs",
        # Stage 5.4 adds independent quota accounting after this boundary.
        "ai_review_quota_gate",
        "ai_review_budget_reservations",
    }
    command.downgrade(cfg, "20261115_0011")
    assert set(inspect(db.engine).get_table_names()) == original_tables
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # Normal Alembic deployment retry is a no-op.
    with db.session() as session:
        after = session.execute(text("SELECT * FROM practice_saved_reviews")).mappings().all()
        assert before == after
    with db.engine.connect() as connection:
        context = MigrationContext.configure(
            connection,
            opts={
                "include_object": lambda obj, name, type_, reflected, compare_to: (
                    (name if type_ == "table" else obj.table.name)
                    in {"shared_ai_reviews", "shared_ai_review_jobs"}
                ),
            },
        )
        assert compare_metadata(context, SharedReviewBase.metadata) == []
    assert not inspect(db.engine).get_foreign_keys("shared_ai_review_jobs")


def test_existing_routes_do_not_import_or_use_shared_foundation():
    root = Path(__file__).resolve().parents[1] / "app"
    exempt = {
        "shared_reviews.py",
        "shared_review_models.py",
        "review_orchestrator.py",
        "shared_adapters.py",
    }
    for file in root.rglob("*.py"):
        # The new internal gateway deliberately verifies existing shared claims.
        # All preexisting public routes retain this architectural guard.
        if "ai_gateway" in file.parts:
            continue
        if file.name not in exempt:
            source = file.read_text()
            assert "shared_ai_reviews" not in source, file
            assert "shared_ai_review_jobs" not in source, file
            assert "SharedReviewRepository" not in source, file
            assert "review_orchestrator" not in source, file
