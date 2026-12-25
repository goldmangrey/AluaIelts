"""Short PostgreSQL coordination with separate synthetic and real-source contracts.

No providers, waits or process-local locks. Trusted source adapters live separately.
A synthetic assertion is deliberately
not a production evidence-validation credential. Never accept these objects from HTTP.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.db.database import Database
from app.modules.practice.shared_review_models import SharedAIReviewJobRow as Job
from app.modules.practice.shared_review_models import SharedAIReviewRow as Review

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Answer = Annotated[
    str, Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9 '().,/:%£$€+\-]+$")
]
UNANSWERED = "__UNANSWERED__"
CHOICE_TYPES = {
    "multiple_choice_single",
    "single_choice",
    "true_false_not_given",
    "yes_no_not_given",
    "matching_information",
    "matching_features",
    "matching_sentence_endings",
}
TEXT_TYPES = {
    "sentence_completion",
    "summary_completion",
    "form_completion",
    "note_completion",
    "table_completion",
    "short_answer",
}
EXACT_TEXT_SCHEMA = "shared-review-exact-short-text-v1"
EXACT_TEXT_TYPES = {"sentence_completion", "note_completion", "table_completion", "short_answer"}


def bounded_text(value: str) -> bool:
    # ASCII letters and in-word punctuation only. No numbers, contact fields or prose.
    return (
        len(value) <= 80
        and 1 <= len(value.split()) <= 5
        and re.fullmatch(
            r" *[A-Za-z]+(?:['-][A-Za-z]+)*(?: +[A-Za-z]+(?:['-][A-Za-z]+)*)* *", value
        )
        is not None
    )


IDENTITY_COLUMNS = (
    "module",
    "category",
    "exam_identity",
    "question_identity",
    "source_digest",
    "prompt_version",
    "validation_version",
    "response_schema_version",
    "model_policy_version",
    "language",
)
FORBIDDEN = {
    "uid",
    "firebase_uid",
    "email",
    "learner_id",
    "owner",
    "user_id",
    "attempt_id",
    "saved_review_id",
    "fingerprint",
    "cached",
}


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class SyntheticSource(Contract):
    kind: Literal["synthetic_fixture"]
    fixture_id: Identifier
    digest: Digest


class TrustedSource(Contract):
    kind: Literal["reading_frozen_v1", "listening_verified_v1"]
    fixture_id: Identifier  # Stable source ID, never a learner/attempt ID.
    digest: Digest


class KeyDocument(Contract):
    key_schema_version: Literal["shared-review-v1", "shared-review-exact-short-text-v1"]
    module: Literal["reading", "listening"]
    exam_identity: Identifier
    question_identity: Identifier
    question_type: Identifier
    source_digest: Digest
    source_provenance: SyntheticSource | TrustedSource
    question_context_digest: Digest
    grading_key_digest: Digest
    grading_policy_version: Identifier
    category: Literal["CORRECT", "INCORRECT", "UNANSWERED"]
    answer_representation: str
    accepted_variant: Answer | None
    group_context_digest: Digest | None
    language: Annotated[str, Field(pattern=r"^[a-z]{2}(?:-[A-Z]{2})?$")]
    prompt_version: Identifier
    validation_version: Identifier
    response_schema_version: Identifier
    model_policy_version: Identifier

    @model_validator(mode="after")
    def eligible(self):
        if self.source_digest != self.source_provenance.digest:
            raise ValueError("Source provenance does not match")
        if self.group_context_digest is not None:
            raise ValueError("Group-dependent sharing is not supported in V1")
        if self.question_type not in CHOICE_TYPES | TEXT_TYPES:
            raise ValueError("Unsupported or ambiguous question type")
        exact = self.key_schema_version == EXACT_TEXT_SCHEMA
        if exact and (
            self.category != "INCORRECT"
            or self.question_type not in EXACT_TEXT_TYPES
            or not bounded_text(self.answer_representation)
            or not isinstance(self.source_provenance, TrustedSource)
        ):
            raise ValueError("Exact short text requires a trusted bounded incorrect answer")
        if self.category == "UNANSWERED":
            if self.answer_representation != UNANSWERED or self.accepted_variant is not None:
                raise ValueError("Unanswered requires its explicit sentinel")
        else:
            if self.question_type in CHOICE_TYPES:
                options = (
                    {"TRUE", "FALSE", "NOT GIVEN"}
                    if self.question_type == "true_false_not_given"
                    else {"YES", "NO", "NOT GIVEN"}
                    if self.question_type == "yes_no_not_given"
                    else set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
                )
                if self.answer_representation not in options:
                    raise ValueError("An exact structured option is required")
            elif self.category == "INCORRECT" and not exact:
                raise ValueError("Incorrect free text requires exact-text policy")
            if self.category == "CORRECT":
                if (
                    not self.answer_representation.strip()
                    or self.accepted_variant != self.answer_representation
                ):
                    raise ValueError("Preserve the exact accepted variant")
            elif self.accepted_variant is not None:
                raise ValueError("Incorrect answers cannot assert an accepted variant")
        return self


def canonical_json(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


@dataclass(frozen=True)
class SharedKey:
    cache_key: str
    canonical_document: str

    @property
    def document(self) -> dict:
        return json.loads(self.canonical_document)


def build_key(document: dict) -> SharedKey:
    """Accept only explicit identity fields; no user/attempt filtering or normalization.

    Stage 2 only accepts synthetic source provenance. Real content/audio verification
    must be supplied by a later trusted adapter, not a boolean supplied by a client.
    """
    validated = KeyDocument.model_validate(document)
    if not isinstance(validated.source_provenance, SyntheticSource):
        raise ValueError("Use the trusted real-source contract")
    encoded = canonical_json(validated.model_dump())
    return SharedKey(hashlib.sha256(encoded.encode("utf-8")).hexdigest(), encoded)


def build_trusted_key(document: dict) -> SharedKey:
    validated = KeyDocument.model_validate(document)
    source = validated.source_provenance
    if not isinstance(source, TrustedSource) or not source.kind.startswith(validated.module):
        raise ValueError("Trusted module/source mismatch")
    encoded = canonical_json(validated.model_dump())
    return SharedKey(hashlib.sha256(encoded.encode("utf-8")).hexdigest(), encoded)


def key_from_document(document: dict) -> SharedKey:
    if document.get("source_provenance", {}).get("kind") == "synthetic_fixture":
        return build_key(document)
    return build_trusted_key(document)


def checked_key(key: SharedKey) -> dict:
    rebuilt = key_from_document(key.document)
    if rebuilt != key:
        raise ValueError("Cache key/document mismatch")
    return rebuilt.document


class SyntheticValidatedReview(Contract):
    """Explicit test-fixture assertion; NOT a Reading/Listening evidence validator."""

    validation_scope: Literal["synthetic_fixture"]
    source_digest: Digest
    fixture_id: Identifier
    validation_version: Identifier
    raw_review: dict
    evidence_provenance: dict
    generation_metadata: dict

    @model_validator(mode="after")
    def bounded_nonpersonal_objects(self):
        def check(value):
            if isinstance(value, dict):
                if any(not isinstance(k, str) or k.lower() in FORBIDDEN for k in value):
                    raise ValueError("Personal/envelope fields are forbidden")
                for item in value.values():
                    check(item)
            elif isinstance(value, list):
                for item in value:
                    check(item)
            elif value is not None and type(value) not in (str, int, float, bool):
                raise ValueError("Only JSON values are allowed")

        if not self.raw_review or not self.evidence_provenance:
            raise ValueError("Explicit synthetic review and evidence are required")
        data = [self.raw_review, self.evidence_provenance, self.generation_metadata]
        check(data)
        if len(canonical_json(data).encode()) > 20_000:
            raise ValueError("Synthetic review payload too large")
        return self


class TrustedValidatedReview(Contract):
    """Server adapter assertion after independent evidence validation; never HTTP input."""

    validation_scope: Literal["reading_frozen_v1", "listening_verified_v1"]
    source_digest: Digest
    fixture_id: Identifier
    validation_version: Identifier
    raw_review: dict
    evidence_provenance: dict
    generation_metadata: dict

    @model_validator(mode="after")
    def bounded_nonpersonal_objects(self):
        # Reuse payload hygiene, not the synthetic provenance credential.
        SyntheticValidatedReview.model_validate(
            self.model_dump() | {"validation_scope": "synthetic_fixture"}
        )
        return self


@dataclass(frozen=True)
class Lease:
    cache_key: str
    fence: int
    token: UUID
    expires_at: datetime
    overall_deadline_at: datetime


@dataclass(frozen=True)
class SharedResult:
    key: SharedKey
    raw_review: dict
    evidence_provenance: dict
    generation_metadata: dict
    quality_status: str


@dataclass(frozen=True)
class ClaimResult:
    status: Literal["claimed", "running", "cached", "retry_later", "exhausted", "invalidated"]
    lease: Lease | None = None
    review: SharedResult | None = None
    retry_at: datetime | None = None


class SharedReviewRepository:
    MAX_ATTEMPTS = 3

    def __init__(self, database: Database):
        if database.engine.dialect.name != "postgresql":
            raise ValueError("Shared coordination requires PostgreSQL")
        self.db = database

    @staticmethod
    def _now(session) -> datetime:
        # Evaluate after acquiring row locks; transaction-start time can already be stale.
        return session.scalar(select(func.clock_timestamp()))

    @staticmethod
    def _result(row, key: SharedKey) -> SharedResult | None:
        if row is None:
            return None
        document = checked_key(key)
        if key_from_document(row.key_document) != key or any(
            getattr(row, name) != document[name] for name in IDENTITY_COLUMNS
        ):
            raise ValueError("Stored cache key/document mismatch")
        expected_quality = (
            "synthetic_validated"
            if document["source_provenance"]["kind"] == "synthetic_fixture"
            else "source_validated"
        )
        if row.invalidated_at is not None or row.quality_status != expected_quality:
            return None
        return SharedResult(
            key,
            json.loads(canonical_json(row.raw_review)),
            json.loads(canonical_json(row.evidence_provenance)),
            json.loads(canonical_json(row.generation_metadata)),
            row.quality_status,
        )

    def lookup(self, key: SharedKey) -> SharedResult | None:
        checked_key(key)
        with self.db.session() as session:
            return self._result(session.get(Review, key.cache_key), key)

    def running(self, key: SharedKey) -> bool:
        """Observe a lease without changing its owner or recovery policy."""
        checked_key(key)
        with self.db.session() as session:
            return (
                session.scalar(
                    select(Job.cache_key).where(
                        Job.cache_key == key.cache_key,
                        Job.status == "running",
                        Job.lease_expires_at > func.clock_timestamp(),
                    )
                )
                is not None
            )

    @staticmethod
    def _lease(job) -> Lease:
        return Lease(
            job.cache_key, job.fence, job.lease_token, job.lease_expires_at, job.overall_deadline_at
        )

    def claim(
        self,
        key: SharedKey,
        *,
        lease_seconds: int = 30,
        overall_seconds: int = 120,
        replay_guard: bool = False,
    ) -> ClaimResult:
        checked_key(key)
        if not (
            type(lease_seconds) is int
            and type(overall_seconds) is int
            and 1 <= lease_seconds <= overall_seconds <= 300
        ):
            raise ValueError("Invalid bounded lease/deadline")
        with self.db.session() as session:
            now = self._now(session)
            inserted = session.scalar(
                insert(Job)
                .values(
                    cache_key=key.cache_key,
                    status="running",
                    fence=1,
                    lease_token=uuid4(),
                    lease_expires_at=now + timedelta(seconds=lease_seconds),
                    overall_deadline_at=now + timedelta(seconds=overall_seconds),
                    attempt_count=1,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_nothing(index_elements=[Job.cache_key])
                .returning(Job.cache_key)
            )
            job = session.scalar(
                select(Job).where(Job.cache_key == key.cache_key).with_for_update()
            )
            if job is None:
                raise ValueError("Claim row disappeared")
            now = self._now(session)
            row = session.get(Review, key.cache_key)
            result = self._result(row, key)
            if row is not None and row.invalidated_at is not None:
                self._finish(job, "exhausted", now, "invalidated")
                return ClaimResult("invalidated")
            if result is not None:
                self._finish(job, "completed", now)
                return ClaimResult("cached", review=result)
            if replay_guard and not inserted:
                from app.modules.practice.ai_gateway.models import Ticket

                consumed = session.scalar(
                    select(Ticket.id)
                    .where(
                        Ticket.scope == "shared",
                        Ticket.claim_identity == key.cache_key,
                        Ticket.claim_fence == job.fence,
                        Ticket.state == "consumed",
                    )
                    .limit(1)
                )
                # Active contenders must wait for the current owner, not revoke it.
                active = (
                    job.status == "running"
                    and job.lease_expires_at is not None
                    and job.lease_expires_at > now
                )
                if consumed is not None and not active:
                    self._finish(job, "exhausted", now, "consumed_unknown")
                    return ClaimResult("exhausted")
            if not inserted:
                if job.status == "completed":
                    raise ValueError("Completed job has no reusable result")
                if (
                    job.status == "running"
                    and job.lease_expires_at is not None
                    and job.lease_expires_at > now
                ):
                    return ClaimResult("running", retry_at=job.lease_expires_at)
                if job.status == "exhausted":
                    return ClaimResult("exhausted")
                if (
                    job.status == "retryable_failed"
                    and job.next_retry_at is not None
                    and job.next_retry_at > now
                ):
                    return ClaimResult("retry_later", retry_at=job.next_retry_at)
                if (
                    job.status == "running"
                    and key.document["source_provenance"]["kind"] != "synthetic_fixture"
                ):
                    # A crashed real owner is recoverable, but never immediately stampede.
                    delay = min(900, 5 * 2 ** min(job.attempt_count - 1, 8))
                    self._finish(
                        job,
                        "retryable_failed",
                        now,
                        "transient_provider",
                        now + timedelta(seconds=delay),
                    )
                    return ClaimResult("retry_later", retry_at=job.next_retry_at)
                if job.attempt_count >= self.MAX_ATTEMPTS and not (
                    job.status == "retryable_failed" and job.last_error_code == "transient_provider"
                ):
                    self._finish(job, "exhausted", now, "attempts_exhausted")
                    return ClaimResult("exhausted")
                job.fence += 1
                job.attempt_count += 1
            job.status, job.lease_token = "running", uuid4()
            job.updated_at = now
            job.lease_expires_at = now + timedelta(seconds=lease_seconds)
            job.overall_deadline_at = now + timedelta(seconds=overall_seconds)
            job.next_retry_at = job.last_error_code = None
            return ClaimResult("claimed", lease=self._lease(job))

    @staticmethod
    def _current(job, lease: Lease, now: datetime) -> bool:
        return bool(
            job
            and job.status == "running"
            and job.fence == lease.fence
            and job.lease_token == lease.token
            and job.lease_expires_at > now
            and job.overall_deadline_at > now
        )

    def _locked(self, session, lease):
        return session.scalar(select(Job).where(Job.cache_key == lease.cache_key).with_for_update())

    def renew(self, lease: Lease, *, lease_seconds: int = 30) -> Lease | None:
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 300:
            raise ValueError("Invalid renewal duration")
        with self.db.session() as session:
            job = session.scalar(
                update(Job)
                .where(
                    Job.cache_key == lease.cache_key,
                    Job.status == "running",
                    Job.fence == lease.fence,
                    Job.lease_token == lease.token,
                    Job.lease_expires_at > func.clock_timestamp(),
                    Job.overall_deadline_at > func.clock_timestamp(),
                )
                .values(
                    updated_at=func.clock_timestamp(),
                    lease_expires_at=func.least(
                        Job.overall_deadline_at,
                        func.greatest(
                            Job.lease_expires_at,
                            func.clock_timestamp() + timedelta(seconds=lease_seconds),
                        ),
                    ),
                )
                .returning(Job)
            )
            return self._lease(job) if job is not None else None

    @staticmethod
    def _finish(job, status, now, error=None, retry_at=None):
        job.status, job.updated_at = status, now
        job.lease_token = job.lease_expires_at = job.overall_deadline_at = None
        job.last_error_code, job.next_retry_at = error, retry_at

    def publish(
        self,
        key: SharedKey,
        lease: Lease,
        review: SyntheticValidatedReview | TrustedValidatedReview,
        *,
        authorize=None,
    ) -> bool:
        document = checked_key(key)
        if document["category"] == "CORRECT":
            raise ValueError("New correct-answer publication is disabled")
        expected_type = (
            SyntheticValidatedReview
            if document["source_provenance"]["kind"] == "synthetic_fixture"
            else TrustedValidatedReview
        )
        if type(review) is not expected_type:
            raise ValueError("Publication validation scope does not match source contract")
        # Revalidate nested mutable dictionaries even when the caller holds a frozen model.
        review = expected_type.model_validate(review.model_dump())
        if (
            lease.cache_key != key.cache_key
            or review.validation_scope != document["source_provenance"]["kind"]
            or review.source_digest != document["source_digest"]
            or review.fixture_id != document["source_provenance"]["fixture_id"]
            or review.validation_version != document["validation_version"]
        ):
            raise ValueError("Publication provenance mismatch")
        with self.db.session() as session:
            job = self._locked(session, lease)
            now = self._now(session)
            if not self._current(job, lease, now):
                return False
            if authorize is not None:
                authorize(session)
            if session.get(Review, key.cache_key) is not None:
                # A result is immutable. Never overwrite a competing/historical result.
                self._result(session.get(Review, key.cache_key), key)
                return False
            session.add(
                Review(
                    cache_key=key.cache_key,
                    key_document=document,
                    **{name: document[name] for name in IDENTITY_COLUMNS},
                    raw_review=review.raw_review,
                    evidence_provenance=review.evidence_provenance,
                    generation_metadata=review.generation_metadata,
                    quality_status=(
                        "synthetic_validated"
                        if isinstance(review, SyntheticValidatedReview)
                        else "source_validated"
                    ),
                    created_at=now,
                    validated_at=now,
                )
            )
            session.flush()  # Any write failure rolls back the result AND job transition.
            # Check expiry again at the final database write, after inserting the result.
            # A lease expiring during publication must roll back both writes.
            completed = session.scalar(
                update(Job)
                .where(
                    Job.cache_key == key.cache_key,
                    Job.status == "running",
                    Job.fence == lease.fence,
                    Job.lease_token == lease.token,
                    Job.lease_expires_at > func.clock_timestamp(),
                    Job.overall_deadline_at > func.clock_timestamp(),
                )
                .values(
                    status="completed",
                    lease_token=None,
                    lease_expires_at=None,
                    overall_deadline_at=None,
                    next_retry_at=None,
                    last_error_code=None,
                    updated_at=func.clock_timestamp(),
                )
                .returning(Job.cache_key)
                .execution_options(synchronize_session=False)
            )
            if completed is None:
                session.rollback()
                return False
            from app.modules.practice.ai_gateway.budget import settle

            settle(session, "shared", lease.cache_key, lease.fence, success=True)
            return True

    def fail(self, lease: Lease, error_code: str, *, retry_seconds: int = 5) -> bool:
        if (
            not isinstance(error_code, str)
            or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", error_code)
            or type(retry_seconds) is not int
            or not 1 <= retry_seconds <= 300
        ):
            raise ValueError("Invalid bounded retry metadata")
        with self.db.session() as session:
            job = self._locked(session, lease)
            now = self._now(session)
            if not self._current(job, lease, now):
                return False
            exhausted = job.attempt_count >= self.MAX_ATTEMPTS
            self._finish(
                job,
                "exhausted" if exhausted else "retryable_failed",
                now,
                error_code,
                None if exhausted else now + timedelta(seconds=retry_seconds),
            )
            return True

    def fail_transient(self, lease: Lease, *, retry_after: int = 0) -> bool:
        """Recoverable provider failure: capped exponential delay, lifetime count retained."""
        if type(retry_after) is not int or not 0 <= retry_after <= 3600:
            raise ValueError("Invalid Retry-After")
        with self.db.session() as session:
            job = self._locked(session, lease)
            now = self._now(session)
            if not self._current(job, lease, now):
                return False
            delay = max(retry_after, min(900, 5 * 2 ** min(job.attempt_count - 1, 8)))
            self._finish(
                job, "retryable_failed", now, "transient_provider", now + timedelta(seconds=delay)
            )
            return True

    def invalidate(self, key: SharedKey) -> bool:
        """Retire an identity, preserving its result. Regenerate with a new version key."""
        checked_key(key)
        with self.db.session() as session:
            job = session.scalar(
                select(Job).where(Job.cache_key == key.cache_key).with_for_update()
            )
            if job is None:
                return False
            row = session.get(Review, key.cache_key)
            if row is not None:
                self._result(row, key)
            now = self._now(session)
            if row is not None:
                row.invalidated_at = now
            job.fence += 1
            self._finish(job, "exhausted", now, "invalidated")
            return True
