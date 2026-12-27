"""Shared orchestration behind default-off dispatch and explicit source adapters.

Synthetic adapters accept only explicitly marked test fixtures. Real adapters are
registered separately behind server flags. Callbacks must be cooperative async I/O (no detached
work), pure evidence validation/assembly, and must not retain SQLAlchemy sessions.
Exhausted keys require operator investigation and a justified versioned new key;
there is deliberately no automatic reset or uncoordinated generation fallback.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

import structlog
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import AluaError, ConflictError, ExternalServiceError, NotFoundError
from app.db.database import Database
from app.modules.listening.models import ListeningAttemptRow
from app.modules.practice.ai_gateway.policy import REVIEW_SECONDS, SHARED_LEASE_SECONDS
from app.modules.practice.models import SavedReviewRow
from app.modules.practice.reviews import fingerprint
from app.modules.practice.shared_reviews import (
    Lease,
    SharedKey,
    SharedResult,
    SharedReviewRepository,
    SyntheticValidatedReview,
    TrustedValidatedReview,
    checked_key,
)
from app.modules.reading.models import ReadingAttemptRow

_log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ReviewRequest:
    module: Literal["reading", "listening"]
    uid: str  # Supplied by the existing authenticated boundary, never by a request body.
    attempt_id: str
    question: str


@dataclass(frozen=True)
class AttemptContext:
    request: ReviewRequest
    input_hash: str
    snapshot: dict
    answers: dict
    result: dict


class PersonalReviews:
    """Existing ownership, completion, fingerprint and uniqueness semantics."""

    def __init__(self, database: Database):
        self.db = database

    @staticmethod
    def _attempt(session, request: ReviewRequest):
        if request.module not in {"reading", "listening"}:
            raise ValueError("Unsupported module")
        model = ListeningAttemptRow if request.module == "listening" else ReadingAttemptRow
        row = session.scalar(
            select(model).where(model.id == request.attempt_id, model.learner_id == request.uid)
        )
        if row is None:
            raise NotFoundError("Attempt not found.")
        if row.status not in {"submitted", "expired"} or not row.result:
            raise ConflictError("Finish the attempt before review.")
        return row

    @staticmethod
    def _query(context: AttemptContext):
        r = context.request
        return select(SavedReviewRow).where(
            SavedReviewRow.owner == r.uid,
            SavedReviewRow.module == r.module,
            SavedReviewRow.attempt_id == r.attempt_id,
            SavedReviewRow.question_id == r.question,
            SavedReviewRow.input_hash == context.input_hash,
        )

    def load(self, request: ReviewRequest) -> tuple[AttemptContext, dict | None]:
        with self.db.session() as session:
            row = self._attempt(session, request)
            context = AttemptContext(
                request,
                fingerprint(row),
                deepcopy(row.snapshot),
                deepcopy(row.answers),
                deepcopy(row.result),
            )
            previous = session.scalar(self._query(context))
            response = (
                {**deepcopy(previous.response), "cached": True, "saved_review_id": previous.id}
                if previous
                else None
            )
            return context, response

    def save(self, context: AttemptContext, response: dict, prompt_version: str) -> dict:
        with self.db.session() as session:
            result = self.save_in_session(session, context, response, prompt_version)
        _log.info(
            "ai_review.personal_saved", extra={"ai_review": {"module": context.request.module}}
        )
        return result

    def save_in_session(
        self, session, context: AttemptContext, response: dict, prompt_version: str
    ):
        """Same persistence contract, callable inside a short fenced completion transaction."""
        r = context.request
        row = self._attempt(session, r)
        session.refresh(row, with_for_update=True)
        if (
            row.learner_id != r.uid
            or row.status not in {"submitted", "expired"}
            or not row.result
            or fingerprint(row) != context.input_hash
        ):
            raise ConflictError("Attempt changed during review.")
        rid = str(uuid4())
        inserted = session.scalar(
            insert(SavedReviewRow)
            .values(
                id=rid,
                owner=r.uid,
                module=r.module,
                attempt_id=r.attempt_id,
                question_id=r.question,
                input_hash=context.input_hash,
                review_type="question_explanation",
                response=deepcopy(response),
                generation={
                    **response.get("generation", {}),
                    "prompt_version": prompt_version,
                    "legacy_cache": bool(response.get("cached")),
                },
                created_at=datetime.now(UTC),
            )
            .on_conflict_do_nothing(
                index_elements=["owner", "module", "attempt_id", "question_id", "input_hash"]
            )
            .returning(SavedReviewRow.id)
        )
        stored = session.scalar(self._query(context))
        if stored is None:
            raise RuntimeError("Personal result disappeared")
        return {
            **deepcopy(stored.response),
            "saved_review_id": stored.id,
            **({"cached": True} if inserted is None else {}),
        }


@dataclass(frozen=True)
class SyntheticAdapter:
    # Eligibility and validation are separate trusted callbacks, not client assertions.
    eligible_key: Callable[[AttemptContext], SharedKey | None]
    generate: Callable[[AttemptContext], Awaitable[object]]
    validate: Callable[
        [AttemptContext, SharedKey, object], SyntheticValidatedReview | TrustedValidatedReview
    ]
    revalidate: Callable[[AttemptContext, SharedResult], bool]
    assemble: Callable[[AttemptContext, SharedResult, bool], dict]


@dataclass(frozen=True)
class TrustedAdapter(SyntheticAdapter):
    """Registered source adapter; optional explicit claim-aware secure generator."""

    generate_claimed: Callable[[AttemptContext, Lease, float], Awaitable[object]] | None = None
    publish_current: Callable[[object], None] | None = None


class TransientGenerationError(Exception):
    def __init__(self, retry_after: int = 0):
        self.retry_after = max(0, min(3600, retry_after))
        self.public_error: AluaError | None = None


class ReadOnlySharedMiss(Exception):
    """Confirmed shared cache miss with writes disabled; allows explicit personal fallback."""


class ReviewOrchestrator:
    """Default-off service with distinct synthetic and trusted source adapters.

    Real requests use one 48s cooperative deadline including context preparation,
    <=43s inference, a 50s lease, and <=40s contender waiting. No detached tasks.
    Synthetic tests retain their shorter budgets. SQLAlchemy operations are synchronous;
    a stalled DB/socket can exceed the cooperative deadline (rollout safety gate).
    """

    def __init__(self, personal: PersonalReviews, shared: SharedReviewRepository):
        self.personal, self.shared = personal, shared

    @staticmethod
    def unavailable() -> ExternalServiceError:
        error = ExternalServiceError("AI review is temporarily unavailable. Please retry.")
        error.headers = {"Retry-After": "5"}
        return error

    async def review(
        self,
        request: ReviewRequest,
        adapter: SyntheticAdapter,
        *,
        write_enabled: bool = False,
        deadline: float | None = None,
        allow_read_only_miss: bool = False,
    ) -> dict:
        # No shared access on personal hits, including while coordination is unavailable.
        context, personal = self.personal.load(request)
        from app.modules.analytics.service import track_event, track_event_and_activity

        track_event(
            "ai_review_requested",
            source="server",
            learner_id=request.uid,
            module=request.module,
            properties={"attempt_id": request.attempt_id, "question_id": request.question},
        )
        if personal is not None:
            _log.info("ai_review.personal_cache_hit", module=request.module)
            track_event_and_activity(
                "ai_review_completed",
                "ai_review_completed_count",
                learner_id=request.uid,
                module=request.module,
                properties={
                    "attempt_id": request.attempt_id,
                    "question_id": request.question,
                    "cache_outcome": "personal_hit",
                },
            )
            return personal
        if (
            not isinstance(adapter, TrustedAdapter)
            and context.snapshot.get("review_fixture_scope") != "synthetic_fixture"
        ):
            raise self.unavailable()
        try:
            budget = REVIEW_SECONDS if isinstance(adapter, TrustedAdapter) else 8
            deadline = min(deadline or (time.monotonic() + budget), time.monotonic() + budget)
            async with asyncio.timeout(max(0, deadline - time.monotonic())):
                return await self._shared(
                    context,
                    adapter,
                    write_enabled,
                    deadline,
                    allow_read_only_miss=allow_read_only_miss,
                )
        except (SQLAlchemyError, ValueError, TimeoutError) as exc:
            from app.modules.analytics.events import normalize_error_code

            err_code = "timeout" if isinstance(exc, TimeoutError) else normalize_error_code(type(exc).__name__)
            track_event(
                "ai_review_failed",
                source="server",
                learner_id=request.uid,
                module=request.module,
                properties={
                    "attempt_id": request.attempt_id,
                    "question_id": request.question,
                    "error_code": err_code,
                },
            )
            raise self.unavailable() from exc

    async def _shared(
        self,
        context: AttemptContext,
        adapter: SyntheticAdapter,
        write_enabled: bool,
        deadline: float,
        *,
        allow_read_only_miss: bool = False,
    ) -> dict:
        key = adapter.eligible_key(context)
        if key is None:
            raise self.unavailable()
        document = checked_key(key)
        if document["category"] == "CORRECT":
            raise self.unavailable()
        if (
            isinstance(adapter, TrustedAdapter)
            and document["source_provenance"]["kind"] == "synthetic_fixture"
        ):
            raise self.unavailable()
        if document["module"] != context.request.module:
            raise self.unavailable()
        found = self.shared.lookup(key)
        if found is not None:
            return self._personal(context, adapter, found, True)
        _log.info("ai_review.shared_cache_miss", module=context.request.module)
        if not write_enabled:
            if allow_read_only_miss:
                raise ReadOnlySharedMiss()
            raise self.unavailable()
        real = isinstance(adapter, TrustedAdapter)
        lease_seconds = SHARED_LEASE_SECONDS if real else 10
        if time.monotonic() >= deadline - 2:
            raise self.unavailable()
        claim = self.shared.claim(
            key,
            lease_seconds=lease_seconds,
            overall_seconds=lease_seconds,
            replay_guard=isinstance(adapter, TrustedAdapter)
            and adapter.generate_claimed is not None,
        )
        if claim.status == "cached":
            if claim.review is None:
                raise self.unavailable()
            return self._personal(context, adapter, claim.review, True)
        if claim.status == "running":
            _log.info(
                "ai_review.generation_contended",
                extra={"ai_review": {"module": context.request.module, "scope": "shared"}},
            )
            # Bounded by the request deadline; every lookup releases its connection.
            waiting_until = min(deadline - 2, time.monotonic() + (40 if real else 5))
            for _ in range(80 if real else 50):
                if time.monotonic() >= waiting_until:
                    break
                delay = min(0.5 if real else 0.1, waiting_until - time.monotonic())
                if time.monotonic() + delay >= deadline - 2:
                    break
                await asyncio.sleep(delay)
                found = self.shared.lookup(key)
                if found is not None:
                    return self._personal(context, adapter, found, True)
                if not self.shared.running(key):
                    # Publication may commit between the result and lease observations.
                    found = self.shared.lookup(key)
                    if found is not None:
                        return self._personal(context, adapter, found, True)
                    break
            raise self.unavailable()
        if claim.status in {"retry_later", "exhausted", "invalidated"}:
            raise self.unavailable()
        if claim.status != "claimed" or claim.lease is None:
            raise self.unavailable()
        _log.info(
            "ai_review.generation_claimed",
            extra={"ai_review": {"module": context.request.module, "scope": "shared"}},
        )
        lease = claim.lease
        try:
            renewed = self.shared.renew(lease, lease_seconds=lease_seconds)
            if renewed is None:
                raise self.unavailable()
            lease = renewed
            remaining = min(43 if real else 6, deadline - time.monotonic() - 3)
            if remaining <= 0:
                raise TimeoutError()
            async with asyncio.timeout(remaining):
                if isinstance(adapter, TrustedAdapter) and adapter.generate_claimed is not None:
                    raw = await adapter.generate_claimed(context, lease, remaining)
                else:
                    raw = await adapter.generate(context)
            try:
                validated = adapter.validate(context, key, raw)
            except (ValueError, ExternalServiceError):
                _log.debug("shared_review event=validation_failed")
                raise
            if time.monotonic() >= deadline - 1:
                raise TimeoutError()
            if isinstance(adapter, TrustedAdapter) and adapter.publish_current is not None:
                published = self.shared.publish(
                    key, lease, validated, authorize=adapter.publish_current
                )
            else:
                published = self.shared.publish(key, lease, validated)
            if not published:
                raise self.unavailable()
            _log.info(
                "ai_review.shared_published",
                extra={"ai_review": {"module": context.request.module, "scope": "shared"}},
            )
        except BaseException as exc:
            # Cancellation is propagated. Conditional failure cannot clear a newer owner.
            code = "cancelled" if isinstance(exc, asyncio.CancelledError) else "generation_failed"
            try:
                if real and isinstance(
                    exc, (TransientGenerationError, TimeoutError, asyncio.CancelledError)
                ):
                    self.shared.fail_transient(lease, retry_after=getattr(exc, "retry_after", 0))
                else:
                    self.shared.fail(lease, code)
            except (SQLAlchemyError, ValueError):
                pass  # Lease expiry recovers when the DB cannot record failure.
            if isinstance(exc, (asyncio.CancelledError, KeyboardInterrupt, SystemExit)):
                raise
            if isinstance(exc, TransientGenerationError) and exc.public_error is not None:
                raise exc.public_error
            raise self.unavailable() from exc
        found = self.shared.lookup(key)
        if found is None:
            raise self.unavailable()
        return self._personal(context, adapter, found, False)

    def _personal(
        self, context: AttemptContext, adapter: SyntheticAdapter, result: SharedResult, cached: bool
    ) -> dict:
        if not adapter.revalidate(context, result):
            raise self.unavailable()
        if cached:
            _log.info("ai_review.shared_cache_hit", module=context.request.module)
        response = adapter.assemble(context, result, cached)
        value = response.get("review", response)
        success = (
            value.get("evidence_status") == "found"
            if context.request.module == "reading"
            else value.get("evidence", {}).get("available") is True
        )
        if not success:
            from app.modules.analytics.service import track_event

            track_event(
                "ai_review_failed",
                source="server",
                learner_id=context.request.uid,
                module=context.request.module,
                properties={
                    "attempt_id": context.request.attempt_id,
                    "question_id": context.request.question,
                    "error_code": "validation_failed",
                },
            )
            raise self.unavailable()
        saved = self.personal.save(context, response, result.key.document["prompt_version"])
        from app.modules.analytics.service import track_event_and_activity

        track_event_and_activity(
            "ai_review_completed",
            "ai_review_completed_count",
            learner_id=context.request.uid,
            module=context.request.module,
            properties={
                "attempt_id": context.request.attempt_id,
                "question_id": context.request.question,
                "cache_outcome": "shared_hit" if cached else "generated",
            },
        )
        return saved
