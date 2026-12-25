"""Durable personal single-flight. Lock order: claim -> tickets -> attempt -> saved review.

Consumed unknown outcomes never automatically authorize new inference. A revalidated
private result may recover them without inference; otherwise operator investigation
is required. Existing retry metadata represents this quarantine without new schema.
"""

from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

import structlog
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.modules.practice.ai_gateway.models import PersonalJob, Ticket
from app.modules.practice.ai_gateway.policy import PERSONAL_LEASE_SECONDS
from app.modules.practice.ai_gateway.protocol import Claim, GatewayError
from app.modules.practice.ai_gateway.service import GatewayDatabase, TicketService
from app.modules.practice.review_orchestrator import PersonalReviews


@dataclass(frozen=True)
class Admission:
    status: str
    claim: Claim | None = None
    response: dict | None = None


class PersonalAdmission:
    def __init__(self, database):
        self.db = GatewayDatabase(database)
        self.personal = PersonalReviews(self.db)

    @staticmethod
    def _identity(context):
        r = context.request
        return (
            PersonalJob.owner == r.uid,
            PersonalJob.module == r.module,
            PersonalJob.attempt_id == r.attempt_id,
            PersonalJob.question_id == r.question,
            PersonalJob.input_hash == context.input_hash,
        )

    @staticmethod
    def _tickets(session, job):
        return list(
            session.scalars(
                select(Ticket)
                .where(
                    Ticket.scope == "personal",
                    Ticket.claim_identity == str(job.id),
                    Ticket.state.in_(["issued", "consumed"]),
                )
                .order_by(Ticket.id)
                .with_for_update()
            )
        )

    @staticmethod
    def _finish(job, status, now, error=None):
        job.status = status
        job.updated_at = now
        job.lease_token = job.lease_expires_at = job.overall_deadline_at = None
        job.last_error_code = error
        if error == "consumed_unknown":
            structlog.get_logger(__name__).info(
                "ai_review.outcome_unknown",
                extra={"ai_review": {"module": job.module, "scope": "personal"}},
            )
        job.next_retry_at = now + timedelta(seconds=5) if status == "retryable_failed" else None

    @staticmethod
    def _claim(job):
        return Claim(
            kind="personal", identity=str(job.id), fence=job.fence, lease_token=str(job.lease_token)
        )

    def running(self, context):
        """Read-only contender status; never renew, claim or burn another ticket."""
        with self.db.session() as session:
            return (
                session.scalar(
                    select(PersonalJob.id).where(
                        *self._identity(context),
                        PersonalJob.status == "running",
                        PersonalJob.lease_expires_at > func.clock_timestamp(),
                    )
                )
                is not None
            )

    def acquire(self, context, *, cache_recovery=False, seconds=PERSONAL_LEASE_SECONDS):
        if type(seconds) is not int or not 1 <= seconds <= 300:
            raise GatewayError(400)
        r = context.request
        with self.db.session() as session:
            now = session.scalar(select(func.clock_timestamp()))
            created = session.scalar(
                insert(PersonalJob)
                .values(
                    id=uuid4(),
                    owner=r.uid,
                    module=r.module,
                    attempt_id=r.attempt_id,
                    question_id=r.question,
                    input_hash=context.input_hash,
                    status="running",
                    fence=1,
                    lease_token=uuid4(),
                    lease_expires_at=now + timedelta(seconds=seconds),
                    overall_deadline_at=now + timedelta(seconds=seconds),
                    attempt_count=1,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_nothing()
                .returning(PersonalJob.id)
            )
            job = session.scalar(
                select(PersonalJob).where(*self._identity(context)).with_for_update()
            )
            tickets = self._tickets(session, job)
            now = session.scalar(select(func.clock_timestamp()))
            TicketService._attempt(session, r, context.input_hash)
            previous = session.scalar(PersonalReviews._query(context))
            if previous is not None:
                for ticket in tickets:
                    if ticket.state == "issued":
                        ticket.state, ticket.revoked_at = "revoked", now
                self._finish(job, "completed", now)
                return Admission(
                    "cached",
                    response={**previous.response, "cached": True, "saved_review_id": previous.id},
                )
            if created is not None:
                return Admission("claimed", self._claim(job))
            if job.status == "revoked" or job.status == "completed":
                return Admission("retry_later")
            if job.status == "running" and job.lease_expires_at > now:
                return Admission("running")
            consumed = any(t.state == "consumed" for t in tickets)
            if job.status == "running":
                for ticket in tickets:
                    if ticket.state == "issued":
                        ticket.state, ticket.revoked_at = "revoked", now
                self._finish(
                    job,
                    "retryable_failed",
                    now,
                    "consumed_unknown" if consumed else "preconsume_failed",
                )
                if not cache_recovery:
                    return Admission("retry_later")
            if not cache_recovery and (
                consumed or job.last_error_code == "consumed_unknown" or job.next_retry_at > now
            ):
                return Admission("retry_later")
            job.fence += 1
            job.attempt_count += 1
            job.status, job.lease_token = "running", uuid4()
            job.updated_at = now
            job.lease_expires_at = job.overall_deadline_at = now + timedelta(seconds=seconds)
            job.next_retry_at = job.last_error_code = None
            return Admission("claimed", self._claim(job))

    def _locked(self, session, claim):
        job = session.scalar(
            select(PersonalJob).where(PersonalJob.id == UUID(claim.identity)).with_for_update()
        )
        if (
            job is None
            or job.status != "running"
            or job.fence != claim.fence
            or (job.lease_token != UUID(claim.lease_token))
        ):
            raise GatewayError(409, "internal_ai_claim_stale")
        return job

    def verify(self, context, claim):
        with self.db.session() as session:
            job = self._locked(session, claim)
            now = session.scalar(select(func.clock_timestamp()))
            if (
                job.input_hash != context.input_hash
                or job.lease_expires_at <= now
                or job.overall_deadline_at <= now
            ):
                raise GatewayError(409, "internal_ai_claim_stale")

    def renew(self, claim, *, seconds=PERSONAL_LEASE_SECONDS):
        if type(seconds) is not int or not 1 <= seconds <= 300:
            raise GatewayError(400)
        with self.db.session() as session:
            job = self._locked(session, claim)
            now = session.scalar(select(func.clock_timestamp()))
            if job.lease_expires_at <= now or job.overall_deadline_at <= now:
                raise GatewayError(409)
            job.lease_expires_at = min(job.overall_deadline_at, now + timedelta(seconds=seconds))
            job.updated_at = now

    def fail(self, claim):
        from app.modules.practice.ai_gateway.budget import settle

        with self.db.session() as session:
            job = self._locked(session, claim)
            tickets = self._tickets(session, job)
            now = session.scalar(select(func.clock_timestamp()))
            consumed = any(t.state == "consumed" for t in tickets)
            settle(session, "personal", claim.identity, claim.fence)
            for ticket in tickets:
                if ticket.state == "issued":
                    ticket.state, ticket.revoked_at = "revoked", now
            self._finish(
                job,
                "retryable_failed",
                now,
                "consumed_unknown" if consumed else "preconsume_failed",
            )

    def complete(self, context, claim, response, prompt_version):
        with self.db.session() as session:
            job = self._locked(session, claim)
            self._tickets(session, job)
            r = context.request
            if (job.owner, job.module, job.attempt_id, job.question_id, job.input_hash) != (
                r.uid,
                r.module,
                r.attempt_id,
                r.question,
                context.input_hash,
            ):
                raise GatewayError(403)
            TicketService._attempt(session, r, context.input_hash)
            # Save and completion roll back together if the claimant expires or loses its fence.
            result = self.personal.save_in_session(session, context, response, prompt_version)
            now = session.scalar(select(func.clock_timestamp()))
            if job.lease_expires_at <= now or job.overall_deadline_at <= now:
                raise GatewayError(409, "internal_ai_claim_stale")
            completed = session.scalar(
                update(PersonalJob)
                .where(
                    PersonalJob.id == job.id,
                    PersonalJob.status == "running",
                    PersonalJob.fence == claim.fence,
                    PersonalJob.lease_token == UUID(claim.lease_token),
                    PersonalJob.lease_expires_at > func.clock_timestamp(),
                    PersonalJob.overall_deadline_at > func.clock_timestamp(),
                )
                .values(
                    status="completed",
                    updated_at=func.clock_timestamp(),
                    lease_token=None,
                    lease_expires_at=None,
                    overall_deadline_at=None,
                    last_error_code=None,
                    next_retry_at=None,
                )
                .returning(PersonalJob.id)
                .execution_options(synchronize_session=False)
            )
            if completed is None:
                raise GatewayError(409, "internal_ai_claim_stale")
            from app.modules.practice.ai_gateway.budget import settle

            settle(session, "personal", claim.identity, claim.fence, success=True)
            structlog.get_logger(__name__).info(
                "ai_review.personal_saved", extra={"ai_review": {"module": r.module}}
            )
            return result


def quarantine_shared(database, lease):
    """Consumed, unpublished shared work requires investigation before another router entry."""
    from app.modules.practice.shared_review_models import SharedAIReviewJobRow
    from app.modules.practice.shared_reviews import SharedReviewRepository

    with GatewayDatabase(database).session() as session:
        job = session.scalar(
            select(SharedAIReviewJobRow)
            .where(SharedAIReviewJobRow.cache_key == lease.cache_key)
            .with_for_update()
        )
        if job is None or job.fence != lease.fence:
            return
        consumed = session.scalar(
            select(Ticket.id)
            .where(
                Ticket.scope == "shared",
                Ticket.claim_identity == lease.cache_key,
                Ticket.claim_fence == lease.fence,
                Ticket.state == "consumed",
            )
            .limit(1)
        )
        if consumed is not None and job.status == "running":
            now = session.scalar(select(func.clock_timestamp()))
            SharedReviewRepository._finish(job, "exhausted", now, "consumed_unknown")
            structlog.get_logger(__name__).info(
                "ai_review.outcome_unknown", extra={"ai_review": {"scope": "shared"}}
            )
