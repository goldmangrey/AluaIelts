"""SQLAlchemy ORM models for R2 AI FinOps (Decimal money types, no sensitive content)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base


class AIModelPricingRow(Base):
    __tablename__ = "ai_model_pricing"
    __table_args__ = (
        UniqueConstraint("provider", "model", "pricing_version", name="uq_ai_pricing_version"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from", name="ck_ai_pricing_dates"
        ),
        Index("ix_ai_pricing_lookup", "provider", "model", "effective_from"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    pricing_version: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    input_per_1m_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    cached_input_per_1m_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    output_per_1m_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    audio_input_per_sec_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    audio_output_per_sec_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    billing_unit: Mapped[str] = mapped_column(String(32), nullable=False, default="token")
    is_free_tier: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pricing_source: Mapped[str | None] = mapped_column(String(256), nullable=True)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AIUsageLedgerRow(Base):
    __tablename__ = "ai_usage_ledger"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_ai_ledger_event_id"),
        UniqueConstraint("provider_attempt_id", name="uq_ai_ledger_attempt_id"),
        CheckConstraint("attempt_number >= 0", name="ck_ai_ledger_attempt_num"),
        CheckConstraint(
            "status IN ('success', 'failure', 'cache_hit', 'skipped')", name="ck_ai_ledger_status"
        ),
        CheckConstraint(
            "usage_source IN ('provider_reported', 'locally_estimated', 'unavailable')",
            name="ck_ai_ledger_usage_source",
        ),
        CheckConstraint(
            "cache_status IN ('miss', 'personal_hit', 'shared_hit', 'single_flight_follower', 'ineligible')",
            name="ck_ai_ledger_cache_status",
        ),
        Index("ix_ai_ledger_occurred_at", "occurred_at"),
        Index("ix_ai_ledger_logical_req", "logical_request_id"),
        Index("ix_ai_ledger_provider_time", "provider", "occurred_at"),
        Index("ix_ai_ledger_module_time", "module", "occurred_at"),
        Index(
            "ix_ai_ledger_learner_time",
            "learner_id",
            "occurred_at",
            postgresql_where=text("learner_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    logical_request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    provider_attempt_id: Mapped[str] = mapped_column(String(160), nullable=False)
    learner_id: Mapped[str | None] = mapped_column(
        String(100), ForeignKey("learner_profiles.learner_id", ondelete="SET NULL"), nullable=True
    )
    ticket_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    module: Mapped[str] = mapped_column(String(32), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reasoning_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    audio_input_seconds: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    audio_output_seconds: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cache_status: Mapped[str] = mapped_column(String(32), nullable=False, default="miss")
    is_retry: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    usage_source: Mapped[str] = mapped_column(String(24), nullable=False, default="unavailable")
    pricing_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actual_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8), nullable=True)
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8), nullable=True)
    full_paid_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AIBudgetLimitRow(Base):
    __tablename__ = "ai_budget_limits"
    __table_args__ = (
        UniqueConstraint("scope", "target_key", name="uq_ai_budget_scope_target"),
        CheckConstraint(
            "scope IN ('global', 'module', 'provider', 'user')", name="ck_ai_budget_scope"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String(32), nullable=False)
    target_key: Mapped[str] = mapped_column(String(128), nullable=False, default="global")
    daily_limit_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    monthly_limit_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    emergency_kill_switch: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
