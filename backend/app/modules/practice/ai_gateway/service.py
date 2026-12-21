"""Trusted service API only. Short DB transactions; no HTTP or public issuance API."""

import json
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import String, cast, delete, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.db.database import Database
from app.modules.practice.ai_gateway.models import PersonalJob, Ticket
from app.modules.practice.ai_gateway.protocol import (
    Claim,
    GatewayError,
    Inference,
    Redemption,
    independent,
    keyring,
    serialize,
    sha,
    sign,
)
from app.modules.practice.review_orchestrator import PersonalReviews, ReviewRequest
from app.modules.practice.reviews import fingerprint
from app.modules.practice.shared_adapters import source_key
from app.modules.practice.shared_review_models import SharedAIReviewJobRow as SharedJob
from app.modules.practice.shared_reviews import SharedReviewRepository

_log = logging.getLogger(__name__)


class GatewayDatabase(Database):
    """Same pool, bounded SQL waits only for this gateway's context/claim sessions."""

    def __init__(self, database):
        self.engine = database.engine
        self._database = database

    @contextmanager
    def session(self):
        with self._database.session() as session:
            session.execute(text("SET LOCAL lock_timeout='250ms'"))
            session.execute(text("SET LOCAL statement_timeout='1000ms'"))
            yield session


@dataclass(frozen=True)
class Binding:
    input_hash: str
    context: dict
    context_digest: str
    source_digest: str | None
    shared_key: str | None


def context_digest(module: str, input_hash: str, context: dict) -> str:
    # Backend-only serializer. Context identity is NOT a shared cache key.
    data = {k: v for k, v in context.items() if k not in {"learner_id", "attempt_id"}}
    return sha(
        json.dumps(
            {
                "version": "gateway-context-v1",
                "module": module,
                "input_hash": input_hash,
                "context": data,
                "prompt_policy": "existing-router-v1",
            },
            sort_keys=True,
            ensure_ascii=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    )


def authoritative(database, request: ReviewRequest, scope: str) -> Binding:
    """Reuses real ownership/completion/verdict/source code; no network I/O."""
    database = database if isinstance(database, GatewayDatabase) else GatewayDatabase(database)
    attempt, _ = PersonalReviews(database).load(request)
    if request.module == "reading":
        from app.modules.reading.ai_review import ReadingAIReview
        from app.modules.reading.catalog import get_catalog
        from app.modules.reading.repository import ReadingRepository
        from app.modules.reading.service import ReadingService

        service = ReadingService(ReadingRepository(database), get_catalog())
        context = ReadingAIReview(service).context(
            request.uid, request.attempt_id, request.question
        )
        saved = next(x for x in attempt.result["positions"] if x["question_id"] == request.question)
        correct = saved["is_correct"]
    else:
        from app.modules.listening.ai_review import AIReview
        from app.modules.listening.catalog import get_catalog
        from app.modules.listening.service import ListeningService

        listening_service = ListeningService(database, get_catalog())
        context = AIReview(listening_service).context(
            request.uid, request.attempt_id, int(request.question)
        )
        saved = next(
            x for x in attempt.result["questions"] if x["question_number"] == int(request.question)
        )
        correct = saved["correct"]
    if correct is not False or saved.get("grading_issue") or context.get("unavailable_reason"):
        raise GatewayError(403, "internal_ai_context_mismatch")
    if context.get("learner_id") != request.uid or context.get("attempt_id") != request.attempt_id:
        raise GatewayError(403, "internal_ai_context_mismatch")
    context = {
        **context,
        "category": "UNANSWERED" if not saved["user_answer"].strip() else "INCORRECT",
    }
    key = (
        source_key(
            request.module,
            attempt,
            {k: v for k, v in context.items() if k != "category"},
            service if request.module == "reading" else listening_service,
        )
        if scope == "shared"
        else None
    )
    if scope == "shared" and key is None:
        raise GatewayError(403, "internal_ai_context_mismatch")
    return Binding(
        attempt.input_hash,
        context,
        context_digest(request.module, attempt.input_hash, context),
        key.document["source_digest"] if key else None,
        key.cache_key if key else None,
    )


def rings(settings):
    first = keyring(settings.ai_gateway_inference_keys)
    second = keyring(settings.ai_gateway_callback_keys)
    independent(first, second)
    return first, second


class TicketService:
    def __init__(self, database, settings=None):
        if database.engine.dialect.name != "postgresql":
            raise ValueError("Gateway requires PostgreSQL")
        self.db = GatewayDatabase(database)
        self.settings = settings or get_settings()

    def _enabled(self, issuance=False):
        if self.settings.ai_review_profile == "SECURE_DEGRADED":
            raise GatewayError(503)
        if not self.settings.internal_ai_gateway_enabled or (
            issuance and not self.settings.ai_inference_ticket_issuance_enabled
        ):
            raise GatewayError(503)
        return rings(self.settings)

    @staticmethod
    def _now(session):
        # Only these gateway transactions get bounded waits; global DB policy unchanged.
        session.execute(text("SET LOCAL lock_timeout='250ms'"))
        session.execute(text("SET LOCAL statement_timeout='1000ms'"))
        return session.scalar(select(func.clock_timestamp()))

    def personal_claim(self, request: ReviewRequest, *, seconds: int = 65) -> Claim:
        """Trusted compatibility facade over the single durable admission implementation."""
        from app.modules.practice.ai_gateway.admission import PersonalAdmission

        self._enabled(issuance=True)
        binding = authoritative(self.db, request, "personal")
        context, _ = PersonalReviews(self.db).load(request)
        if context.input_hash != binding.input_hash:
            raise GatewayError(403, "internal_ai_context_mismatch")
        result = PersonalAdmission(self.db).acquire(context, seconds=seconds)
        if result.status != "claimed" or result.claim is None:
            raise GatewayError(409, "internal_ai_claim_stale")
        return result.claim

    @staticmethod
    def _attempt(session, request, expected_hash):
        row = PersonalReviews._attempt(session, request)
        # Lock the frozen row for the short final revalidation, no nested checkout.
        session.refresh(row, with_for_update=True)
        if (
            row.learner_id != request.uid
            or row.status not in {"submitted", "expired"}
            or (fingerprint(row) != expected_hash)
        ):
            raise GatewayError(403, "internal_ai_context_mismatch")

    def _claim(self, session, claim, request, input_hash):
        model = SharedJob if claim.kind == "shared" else PersonalJob
        column = SharedJob.cache_key if claim.kind == "shared" else PersonalJob.id
        identity = claim.identity if claim.kind == "shared" else UUID(claim.identity)
        job = session.scalar(select(model).where(column == identity).with_for_update())
        now = session.scalar(select(func.clock_timestamp()))
        valid = job is not None and job.status == "running" and job.fence == claim.fence
        valid = valid and job.lease_token == UUID(claim.lease_token)
        valid = valid and job.lease_expires_at > now and job.overall_deadline_at > now
        if claim.kind == "shared":
            if valid:
                # Reuse the existing shared current-lease predicate as well.
                valid = SharedReviewRepository._current(
                    job, SharedReviewRepository._lease(job), now
                )
        elif valid:
            valid = (job.owner, job.module, job.attempt_id, job.question_id, job.input_hash) == (
                request.uid,
                request.module,
                request.attempt_id,
                request.question,
                input_hash,
            )
        if not valid:
            raise GatewayError(409, "internal_ai_claim_stale")
        return job, now

    def issue(
        self, request: ReviewRequest, claim: Claim, *, generation_seconds: int | None = None
    ) -> tuple[bytes, dict[str, str]]:
        first, _ = self._enabled(issuance=True)
        binding = authoritative(self.db, request, claim.kind)
        if claim.kind == "shared" and binding.shared_key != claim.identity:
            raise GatewayError(403, "internal_ai_context_mismatch")
        try:
            with self.db.session() as session:
                self._now(session)
                job, now = self._claim(session, claim, request, binding.input_hash)
                self._attempt(session, request, binding.input_hash)
                deadline_ms = int(
                    min(job.lease_expires_at, job.overall_deadline_at).timestamp() * 1000
                )
                if generation_seconds is not None:
                    if type(generation_seconds) is not int or not 1 <= generation_seconds <= 60:
                        raise GatewayError(400)
                    deadline_ms = min(
                        deadline_ms, int(now.timestamp() * 1000) + generation_seconds * 1000
                    )
                deadline = datetime.fromtimestamp(deadline_ms / 1000, UTC)
                expires = min(now + timedelta(seconds=15), deadline)
                if expires <= now:
                    raise GatewayError(409)
                obj = Inference(
                    version="alua-ai-v1",
                    ticket_id=str(uuid4()),
                    module=request.module,
                    scope=claim.kind,
                    owner=request.uid,
                    attempt_id=request.attempt_id,
                    question_id=request.question,
                    input_hash=binding.input_hash,
                    context_fingerprint=binding.context["fingerprint"],
                    context_digest=binding.context_digest,
                    source_digest=binding.source_digest,
                    claim=claim,
                    generation_deadline=deadline_ms,
                )
                raw = serialize(obj)
                audience = "alua-worker:" + self.settings.ai_gateway_environment
                headers = sign(
                    raw,
                    obj,
                    kid=self.settings.ai_gateway_inference_kid,
                    keys=first,
                    path=f"/api/internal/ai/{request.module}/infer",
                    audience=audience,
                    timestamp=int(now.timestamp()),
                )
                from app.modules.practice.ai_gateway.budget import reserve

                reserve(session, self.settings, request, claim, UUID(obj.ticket_id), deadline)
                session.add(
                    Ticket(
                        id=UUID(obj.ticket_id),
                        state="issued",
                        module=obj.module,
                        scope=obj.scope,
                        owner=obj.owner,
                        attempt_id=obj.attempt_id,
                        question_id=obj.question_id,
                        input_hash=obj.input_hash,
                        context_fingerprint=obj.context_fingerprint,
                        context_digest=obj.context_digest,
                        source_digest=obj.source_digest,
                        request_body_sha256=sha(raw),
                        kid=headers["x-alua-ai-kid"],
                        audience=audience,
                        claim_identity=claim.identity,
                        claim_fence=claim.fence,
                        claim_token_digest=sha(claim.lease_token.encode()),
                        issued_at=now,
                        expires_at=expires,
                        generation_deadline_at=deadline,
                        consumed_at=None,
                        redemption_id=None,
                        revoked_at=None,
                    )
                )
        except IntegrityError as exc:
            raise GatewayError(409) from exc
        _log.info("internal_ai_ticket_issued")
        _log.info(
            "ai_review.ticket_issued",
            extra={"ai_review": {"module": request.module, "scope": claim.kind}},
        )
        return raw, headers

    @staticmethod
    def _matches(ticket, obj, digest):
        return all(
            getattr(ticket, field) == getattr(obj, field)
            for field in (
                "module",
                "scope",
                "owner",
                "attempt_id",
                "question_id",
                "input_hash",
                "context_fingerprint",
                "context_digest",
                "source_digest",
            )
        ) and (
            ticket.request_body_sha256 == digest
            and ticket.claim_identity == obj.claim.identity
            and ticket.claim_fence == obj.claim.fence
            and ticket.claim_token_digest == sha(obj.claim.lease_token.encode())
            and int(ticket.generation_deadline_at.timestamp() * 1000) == obj.generation_deadline
        )

    def redeem(self, redemption: Redemption) -> dict:
        self._enabled()
        obj = redemption.inference
        request = ReviewRequest(obj.module, obj.owner, obj.attempt_id, obj.question_id)
        binding = authoritative(self.db, request, obj.scope)
        if (
            binding.input_hash != obj.input_hash
            or binding.context_digest != obj.context_digest
            or binding.context["fingerprint"] != obj.context_fingerprint
            or binding.source_digest != obj.source_digest
            or obj.scope == "shared"
            and binding.shared_key != obj.claim.identity
        ):
            raise GatewayError(403, "internal_ai_context_mismatch")
        # Bound response BEFORE consumption. No credentials or claim token in returned context.
        context = {
            k: v for k, v in binding.context.items() if k not in {"learner_id", "attempt_id"}
        }
        response = dict(
            ticket_id=obj.ticket_id,
            redemption_id=redemption.redemption_id,
            module=obj.module,
            scope=obj.scope,
            context_digest=obj.context_digest,
            source_digest=obj.source_digest,
            generation_deadline=obj.generation_deadline,
            context=context,
        )
        if len(serialize(response)) > 160_000:
            raise GatewayError(413)
        with self.db.session() as session:
            self._now(session)
            job, _ = self._claim(session, obj.claim, request, obj.input_hash)  # claim -> ticket
            ticket = session.scalar(
                select(Ticket).where(Ticket.id == UUID(obj.ticket_id)).with_for_update()
            )
            now = session.scalar(select(func.clock_timestamp()))
            if ticket is None or ticket.state != "issued" or ticket.expires_at <= now:
                raise GatewayError(409, "internal_ai_ticket_replay")
            if not self._matches(ticket, obj, redemption.inference_body_sha256):
                raise GatewayError(403, "internal_ai_context_mismatch")
            # Do not honor a ticket whose admission deadline was shortened since issuance.
            # With the claim row locked, the final ticket-deadline SQL predicate also
            # proves that this claim remains live at atomic consumption.
            if (
                job.lease_expires_at < ticket.generation_deadline_at
                or job.overall_deadline_at < ticket.generation_deadline_at
            ):
                raise GatewayError(409, "internal_ai_claim_stale")
            self._attempt(session, request, obj.input_hash)
            clock = session.scalar(select(func.clock_timestamp()))
            if job.lease_expires_at <= clock or job.overall_deadline_at <= clock:
                raise GatewayError(409, "internal_ai_claim_stale")
            # Final DB-clock predicate after all potentially blocking work.
            consumed = session.scalar(
                update(Ticket)
                .where(
                    Ticket.id == ticket.id,
                    Ticket.state == "issued",
                    Ticket.expires_at > func.clock_timestamp(),
                    Ticket.generation_deadline_at > func.clock_timestamp(),
                )
                .values(
                    state="consumed",
                    consumed_at=func.clock_timestamp(),
                    redemption_id=UUID(redemption.redemption_id),
                )
                .returning(Ticket.id)
            )
            if consumed is None:
                raise GatewayError(409)
        _log.info("internal_ai_ticket_consumed")
        _log.info(
            "ai_review.ticket_consumed",
            extra={"ai_review": {"module": obj.module, "scope": obj.scope}},
        )
        return response

    def revoke(self, obj: Inference) -> bool:
        self._enabled()
        request = ReviewRequest(obj.module, obj.owner, obj.attempt_id, obj.question_id)
        with self.db.session() as session:
            self._now(session)
            # Lock even a stale claim; revocation must remain possible after invalidation.
            model = SharedJob if obj.scope == "shared" else PersonalJob
            column = SharedJob.cache_key if obj.scope == "shared" else PersonalJob.id
            identity = obj.claim.identity if obj.scope == "shared" else UUID(obj.claim.identity)
            session.scalar(select(model).where(column == identity).with_for_update())
            return (
                session.scalar(
                    update(Ticket)
                    .where(
                        Ticket.id == UUID(obj.ticket_id),
                        Ticket.owner == request.uid,
                        Ticket.state == "issued",
                    )
                    .values(state="revoked", revoked_at=func.clock_timestamp())
                    .returning(Ticket.id)
                )
                is not None
            )

    def cleanup(self, *, retention_days: int = 7, batch: int = 100) -> int:
        self._enabled()
        if not 1 <= retention_days <= 365 or not 1 <= batch <= 1000:
            raise GatewayError(400)
        # Ticket-only maintenance never takes claim locks or revives terminal records.
        with self.db.session() as session:
            now = self._now(session)
            ids = list(
                session.scalars(
                    select(Ticket.id)
                    .where(
                        Ticket.expires_at <= now,
                        Ticket.state == "issued",
                    )
                    .limit(batch)
                    .with_for_update(skip_locked=True)
                )
            )
            if ids:
                session.execute(update(Ticket).where(Ticket.id.in_(ids)).values(state="expired"))
            old = list(
                session.scalars(
                    select(Ticket.id)
                    .where(
                        Ticket.expires_at < now - timedelta(days=retention_days),
                        Ticket.state != "issued",
                        # Consumption evidence is retained while an outcome is unresolved,
                        # including a crashed cache-only recovery on a later personal fence.
                        or_(
                            Ticket.state != "consumed",
                            (Ticket.scope == "personal")
                            & select(PersonalJob.id)
                            .where(
                                cast(PersonalJob.id, String) == Ticket.claim_identity,
                                PersonalJob.status == "completed",
                            )
                            .exists(),
                            (Ticket.scope == "shared")
                            & select(SharedJob.cache_key)
                            .where(
                                SharedJob.cache_key == Ticket.claim_identity,
                                SharedJob.status == "completed",
                            )
                            .exists(),
                        ),
                    )
                    .limit(batch)
                    .with_for_update(skip_locked=True)
                )
            )
            if old:
                session.execute(delete(Ticket).where(Ticket.id.in_(old)))
            return len(ids) + len(old)
