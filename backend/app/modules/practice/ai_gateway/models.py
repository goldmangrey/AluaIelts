"""Additive tables on the isolated Stage 2 metadata, never historical Base metadata."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Index, String, UniqueConstraint, Uuid
from sqlalchemy import text as sql
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.practice.shared_review_models import SharedReviewBase


class PersonalJob(SharedReviewBase):
    __tablename__ = "personal_ai_review_jobs"
    __table_args__ = (
        UniqueConstraint(
            "owner",
            "module",
            "attempt_id",
            "question_id",
            "input_hash",
            name="uq_personal_ai_input",
        ),
        CheckConstraint("module IN ('reading','listening')", name="ck_personal_ai_module"),
        CheckConstraint("input_hash ~ '^[0-9a-f]{64}$'", name="ck_personal_ai_hash"),
        CheckConstraint(
            "status IN ('running','completed','retryable_failed','revoked')",
            name="ck_personal_ai_status",
        ),
        CheckConstraint("fence >= 1 AND attempt_count >= 1", name="ck_personal_ai_fence"),
        CheckConstraint("updated_at >= created_at", name="ck_personal_ai_times"),
        CheckConstraint(
            "(status='running' AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL "
            "AND overall_deadline_at IS NOT NULL AND lease_expires_at > updated_at "
            "AND lease_expires_at <= overall_deadline_at AND next_retry_at IS NULL "
            "AND last_error_code IS NULL) OR (status<>'running' AND lease_token IS NULL "
            "AND lease_expires_at IS NULL AND overall_deadline_at IS NULL)",
            name="ck_personal_ai_lease",
        ),
        CheckConstraint(
            "(status='retryable_failed' AND next_retry_at IS NOT NULL "
            "AND next_retry_at >= updated_at AND last_error_code IS NOT NULL) OR "
            "(status<>'retryable_failed' AND next_retry_at IS NULL)",
            name="ck_personal_ai_retry",
        ),
        CheckConstraint(
            "last_error_code IS NULL OR last_error_code ~ '^[a-z][a-z0-9_]{0,63}$'",
            name="ck_personal_ai_error",
        ),
        Index(
            "ix_personal_ai_expiry", "lease_expires_at", postgresql_where=sql("status='running'")
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    owner: Mapped[str] = mapped_column(String(100))
    module: Mapped[str] = mapped_column(String(16))
    attempt_id: Mapped[str] = mapped_column(String(36))
    question_id: Mapped[str] = mapped_column(String(100))
    input_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    fence: Mapped[int] = mapped_column(BigInteger)
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    overall_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(BigInteger)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Ticket(SharedReviewBase):
    __tablename__ = "ai_inference_tickets"
    __table_args__ = (
        UniqueConstraint("scope", "claim_identity", "claim_fence", name="uq_ai_ticket_generation"),
        CheckConstraint("module IN ('reading','listening')", name="ck_ai_ticket_module"),
        CheckConstraint("scope IN ('shared','personal')", name="ck_ai_ticket_scope"),
        CheckConstraint(
            "state IN ('issued','consumed','expired','revoked')", name="ck_ai_ticket_state"
        ),
        CheckConstraint("claim_fence >= 1", name="ck_ai_ticket_fence"),
        CheckConstraint(
            "expires_at > issued_at AND expires_at <= issued_at + interval '15 seconds' "
            "AND generation_deadline_at >= expires_at",
            name="ck_ai_ticket_expiry",
        ),
        CheckConstraint(
            "input_hash ~ '^[0-9a-f]{64}$' AND context_fingerprint ~ '^[0-9a-f]{64}$' "
            "AND context_digest ~ '^[0-9a-f]{64}$' AND request_body_sha256 ~ '^[0-9a-f]{64}$' "
            "AND claim_token_digest ~ '^[0-9a-f]{64}$'",
            name="ck_ai_ticket_hashes",
        ),
        CheckConstraint(
            "(scope='shared' AND claim_identity ~ '^[0-9a-f]{64}$' "
            "AND source_digest IS NOT NULL AND source_digest ~ '^[0-9a-f]{64}$') OR "
            "(scope='personal' AND source_digest IS NULL "
            "AND claim_identity ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
            "[0-9a-f]{4}-[0-9a-f]{12}$')",
            name="ck_ai_ticket_claim",
        ),
        CheckConstraint(
            "(state='consumed' AND consumed_at IS NOT NULL AND redemption_id IS NOT NULL "
            "AND consumed_at >= issued_at AND consumed_at < expires_at AND revoked_at IS NULL) OR "
            "(state='revoked' AND revoked_at IS NOT NULL AND revoked_at >= issued_at "
            "AND consumed_at IS NULL AND redemption_id IS NULL) OR "
            "(state IN ('issued','expired') AND consumed_at IS NULL "
            "AND redemption_id IS NULL AND revoked_at IS NULL)",
            name="ck_ai_ticket_state_times",
        ),
        Index("ix_ai_ticket_expiry", "expires_at", postgresql_where=sql("state='issued'")),
        Index("ix_ai_ticket_cleanup", "expires_at", postgresql_where=sql("state<>'issued'")),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    state: Mapped[str] = mapped_column(String(16))
    module: Mapped[str] = mapped_column(String(16))
    scope: Mapped[str] = mapped_column(String(16))
    owner: Mapped[str] = mapped_column(String(100))
    attempt_id: Mapped[str] = mapped_column(String(36))
    question_id: Mapped[str] = mapped_column(String(100))
    input_hash: Mapped[str] = mapped_column(String(64))
    context_fingerprint: Mapped[str] = mapped_column(String(64))
    context_digest: Mapped[str] = mapped_column(String(64))
    source_digest: Mapped[str | None] = mapped_column(String(64))
    request_body_sha256: Mapped[str] = mapped_column(String(64))
    kid: Mapped[str] = mapped_column(String(32))
    audience: Mapped[str] = mapped_column(String(64))
    claim_identity: Mapped[str] = mapped_column(String(64))
    claim_fence: Mapped[int] = mapped_column(BigInteger)
    claim_token_digest: Mapped[str] = mapped_column(String(64))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    generation_deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    redemption_id: Mapped[UUID | None] = mapped_column(Uuid)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
