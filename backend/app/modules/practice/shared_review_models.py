"""Additive, isolated shared-cache tables. Access is gated by server-side shared review flags."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Index, String, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class SharedReviewBase(DeclarativeBase):
    # Revision 0001 creates Base.metadata. Keep new tables out of historical revisions.
    pass


class SharedAIReviewRow(SharedReviewBase):
    __tablename__ = "shared_ai_reviews"
    __table_args__ = (
        CheckConstraint("cache_key ~ '^[0-9a-f]{64}$'", name="ck_shared_review_key"),
        CheckConstraint("module IN ('reading','listening')", name="ck_shared_review_module"),
        CheckConstraint(
            "category IN ('CORRECT','INCORRECT','UNANSWERED')", name="ck_shared_review_category"
        ),
        CheckConstraint("source_digest ~ '^[0-9a-f]{64}$'", name="ck_shared_review_source"),
        CheckConstraint(
            "quality_status IN ('synthetic_validated','source_validated')",
            name="ck_shared_review_quality",
        ),
        CheckConstraint(
            "jsonb_typeof(key_document) = 'object' AND jsonb_typeof(raw_review) = 'object'"
            " AND jsonb_typeof(evidence_provenance) = 'object'"
            " AND jsonb_typeof(generation_metadata) = 'object'",
            name="ck_shared_review_objects",
        ),
        CheckConstraint(
            "validated_at >= created_at AND"
            " (invalidated_at IS NULL OR invalidated_at >= validated_at)",
            name="ck_shared_review_times",
        ),
        CheckConstraint(
            "length(exam_identity) > 0 AND length(question_identity) > 0 AND"
            " length(prompt_version) > 0 AND length(validation_version) > 0 AND"
            " length(response_schema_version) > 0 AND length(model_policy_version) > 0 AND"
            " length(language) > 0",
            name="ck_shared_review_identity",
        ),
        Index("ix_shared_review_source", "module", "question_identity", "source_digest"),
    )
    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    key_document: Mapped[dict] = mapped_column(JSONB)
    module: Mapped[str] = mapped_column(String(16))
    category: Mapped[str] = mapped_column(String(16))
    exam_identity: Mapped[str] = mapped_column(String(128))
    question_identity: Mapped[str] = mapped_column(String(128))
    source_digest: Mapped[str] = mapped_column(String(64))
    prompt_version: Mapped[str] = mapped_column(String(128))
    validation_version: Mapped[str] = mapped_column(String(128))
    response_schema_version: Mapped[str] = mapped_column(String(128))
    model_policy_version: Mapped[str] = mapped_column(String(128))
    language: Mapped[str] = mapped_column(String(16))
    raw_review: Mapped[dict] = mapped_column(JSONB)
    evidence_provenance: Mapped[dict] = mapped_column(JSONB)
    generation_metadata: Mapped[dict] = mapped_column(JSONB)
    quality_status: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    validated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SharedAIReviewJobRow(SharedReviewBase):
    __tablename__ = "shared_ai_review_jobs"
    __table_args__ = (
        CheckConstraint("cache_key ~ '^[0-9a-f]{64}$'", name="ck_shared_job_key"),
        CheckConstraint(
            "status IN ('running','completed','retryable_failed','exhausted')",
            name="ck_shared_job_status",
        ),
        CheckConstraint(
            "fence >= 1 AND attempt_count >= 1 AND fence >= attempt_count",
            name="ck_shared_job_counters",
        ),
        CheckConstraint(
            "(status = 'running' AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL"
            " AND overall_deadline_at IS NOT NULL AND lease_expires_at <= overall_deadline_at"
            " AND lease_expires_at > updated_at AND next_retry_at IS NULL"
            " AND last_error_code IS NULL) OR"
            " (status <> 'running' AND lease_token IS NULL AND lease_expires_at IS NULL"
            " AND overall_deadline_at IS NULL)",
            name="ck_shared_job_lease",
        ),
        CheckConstraint(
            "(status = 'retryable_failed' AND next_retry_at IS NOT NULL"
            " AND next_retry_at >= updated_at AND last_error_code IS NOT NULL) OR"
            " (status = 'exhausted' AND next_retry_at IS NULL AND last_error_code IS NOT NULL) OR"
            " (status IN ('running','completed') AND next_retry_at IS NULL"
            " AND last_error_code IS NULL)",
            name="ck_shared_job_retry",
        ),
        CheckConstraint(
            "last_error_code IS NULL OR last_error_code ~ '^[a-z][a-z0-9_]{0,63}$'",
            name="ck_shared_job_error",
        ),
        CheckConstraint("updated_at >= created_at", name="ck_shared_job_times"),
        Index(
            "ix_shared_job_expiry", "lease_expires_at", postgresql_where=text("status = 'running'")
        ),
        Index(
            "ix_shared_job_retry",
            "next_retry_at",
            postgresql_where=text("status = 'retryable_failed'"),
        ),
    )
    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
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
