"""Fixed UTC-window admissions, not token prices. Claim -> attempt -> singleton quota gate.

Reservation and ticket commit atomically. Unknown consumption is never refunded;
active slots expire at the signed deadline + 5s, so crashes cannot hold them forever.
"""

import logging
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    Uuid,
    func,
    select,
    true,
    update,
)
from sqlalchemy import text as sql
from sqlalchemy.orm import Mapped, mapped_column

from app.core.exceptions import AluaError
from app.modules.practice.shared_review_models import SharedReviewBase

_log = logging.getLogger(__name__)


class BudgetExceeded(AluaError):
    pass


class QuotaGate(SharedReviewBase):
    __tablename__ = "ai_review_quota_gate"
    __table_args__ = (CheckConstraint("id=1", name="ck_ai_quota_singleton"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)


class Reservation(SharedReviewBase):
    __tablename__ = "ai_review_budget_reservations"
    __table_args__ = (
        CheckConstraint("scope IN ('personal','shared')", name="ck_ai_budget_scope"),
        CheckConstraint("module IN ('reading','listening')", name="ck_ai_budget_module"),
        CheckConstraint("fence>=1", name="ck_ai_budget_fence"),
        CheckConstraint("active_until>admitted_at", name="ck_ai_budget_deadline"),
        Index("ix_ai_budget_window", "admitted_at", "owner"),
        Index("ix_ai_budget_active", "active_until"),
        Index(
            "ix_ai_budget_unreleased",
            "scope",
            "claim_identity",
            "fence",
            postgresql_where=sql("released_at IS NULL"),
        ),
    )
    ticket_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    scope: Mapped[str] = mapped_column(String(16))
    claim_identity: Mapped[str] = mapped_column(String(64))
    fence: Mapped[int] = mapped_column(Integer)
    module: Mapped[str] = mapped_column(String(16))
    owner: Mapped[str] = mapped_column(String(100))
    admitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    active_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def reserve(session, settings, request, claim, ticket_id, deadline):
    if settings.ai_review_quota_mode == "off":
        return
    if session.scalar(select(QuotaGate.id).where(QuotaGate.id == 1).with_for_update()) != 1:
        raise ValueError("AI quota schema is not initialized")
    now = session.scalar(select(func.clock_timestamp()))
    seconds = settings.ai_review_quota_window_seconds
    start = datetime.fromtimestamp(int(now.timestamp()) // seconds * seconds, now.tzinfo)
    end = start + timedelta(seconds=seconds)
    window = Reservation.admitted_at >= start
    active = (Reservation.active_until > now) & Reservation.released_at.is_(None)
    learner = Reservation.owner == request.uid
    counts = session.execute(
        select(
            func.count().filter(window),
            func.count().filter(window & learner),
            func.count().filter(active),
            func.count().filter(active & learner),
        ).where(window | active)
    ).one()
    limits = [
        settings.ai_review_quota_global_limit,
        settings.ai_review_quota_learner_limit,
        settings.ai_review_quota_global_concurrency,
        settings.ai_review_quota_learner_concurrency,
    ]
    rejected = [
        i
        for i, (count, limit) in enumerate(zip(counts, limits, strict=True))
        if limit is not None and count >= limit
    ]
    if rejected:
        _log.info(
            "ai_review.quota_rejected",
            extra={
                "ai_review": {"module": request.module, "outcome": settings.ai_review_quota_mode}
            },
        )
        if settings.ai_review_quota_mode == "enforce":
            retry_at = end if any(i < 2 for i in rejected) else now
            if any(i >= 2 for i in rejected):
                # Latest active deadline is conservative even when learner slots are exhausted.
                active_end = session.scalar(
                    select(func.max(Reservation.active_until)).where(active)
                )
                if active_end is not None:
                    retry_at = max(retry_at, active_end)
            retry = max(1, int((retry_at - now).total_seconds()) + 1)
            raise BudgetExceeded(
                "Please retry shortly.",
                "ai_review_rate_limited",
                429,
                headers={"Retry-After": str(retry)},
            )
    session.add(
        Reservation(
            ticket_id=ticket_id,
            scope=claim.kind,
            claim_identity=claim.identity,
            fence=claim.fence,
            module=request.module,
            owner=request.uid,
            admitted_at=now,
            active_until=deadline + timedelta(seconds=5),
            released_at=None,
        )
    )
    _log.info(
        "ai_review.quota_reserved",
        extra={"ai_review": {"module": request.module, "outcome": settings.ai_review_quota_mode}},
    )


def settle(session, scope, identity, fence, *, success=False):
    from app.core.config import get_settings
    from app.modules.practice.ai_gateway.models import Ticket

    if get_settings().ai_review_quota_mode == "off":
        return
    consumed = (
        select(Ticket.id)
        .where(
            Ticket.scope == scope,
            Ticket.claim_identity == identity,
            Ticket.claim_fence == fence,
            Ticket.state == "consumed",
        )
        .exists()
    )
    session.execute(
        update(Reservation)
        .where(
            Reservation.scope == scope,
            Reservation.claim_identity == identity,
            Reservation.fence == fence,
            Reservation.released_at.is_(None),
            true() if success else ~consumed,
        )
        .values(released_at=func.clock_timestamp())
    )
