"""Failure-isolated AI FinOps service (Stage R2).

Uses exact Decimal cost math and opens its own short DB session so telemetry
failures never interrupt learning flows.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.db.database import Database, get_database
from app.modules.finops.cost import PricingSnapshot, compute_costs
from app.modules.finops.models import AIBudgetLimitRow, AIModelPricingRow, AIUsageLedgerRow

_log = logging.getLogger(__name__)


def _utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def resolve_pricing(
    session, provider: str | None, model: str | None, occurred_at: datetime
) -> PricingSnapshot | None:
    """Resolve the pricing row effective at occurred_at (historical accuracy)."""
    if not provider or not model:
        return None
    row = session.scalar(
        select(AIModelPricingRow)
        .where(
            AIModelPricingRow.provider == provider,
            AIModelPricingRow.model == model,
            AIModelPricingRow.effective_from <= occurred_at,
            or_(AIModelPricingRow.effective_to.is_(None), AIModelPricingRow.effective_to > occurred_at),
        )
        .order_by(AIModelPricingRow.effective_from.desc())
        .limit(1)
    )
    if row is None:
        return None
    return PricingSnapshot(
        pricing_version=row.pricing_version,
        input_per_1m_usd=row.input_per_1m_usd,
        cached_input_per_1m_usd=row.cached_input_per_1m_usd,
        output_per_1m_usd=row.output_per_1m_usd,
        audio_input_per_sec_usd=row.audio_input_per_sec_usd,
        audio_output_per_sec_usd=row.audio_output_per_sec_usd,
        is_free_tier=row.is_free_tier,
    )


def record_usage_attempt(
    *,
    logical_request_id: str,
    provider_attempt_id: str,
    module: str,
    task_type: str,
    status: str,
    learner_id: str | None = None,
    ticket_id: UUID | None = None,
    provider: str | None = None,
    model: str | None = None,
    attempt_number: int = 1,
    input_tokens: int | None = None,
    cached_input_tokens: int | None = None,
    output_tokens: int | None = None,
    reasoning_tokens: int | None = None,
    total_tokens: int | None = None,
    audio_input_seconds: Decimal | None = None,
    audio_output_seconds: Decimal | None = None,
    provider_reported_cost_usd: Decimal | None = None,
    latency_ms: int | None = None,
    error_code: str | None = None,
    cache_status: str = "miss",
    is_retry: bool = False,
    is_fallback: bool = False,
    usage_source: str | None = None,
    occurred_at: datetime | None = None,
    event_id: UUID | None = None,
    database: Database | None = None,
) -> bool:
    """Record one provider attempt or cache event into ai_usage_ledger (idempotent).

    Returns False without touching PostgreSQL when AI_FINOPS_ENABLED or
    AI_USAGE_TRACKING_ENABLED is false.
    """
    settings = get_settings()
    if not settings.ai_finops_enabled or not settings.ai_usage_tracking_enabled:
        return False

    ts = _utc(occurred_at)
    now = datetime.now(UTC)
    resolved_source = usage_source or (
        "provider_reported"
        if (input_tokens is not None or output_tokens is not None or audio_input_seconds is not None)
        else "unavailable"
    )

    try:
        db = database or get_database()
        with db.session() as session:
            pricing = (
                resolve_pricing(session, provider, model, ts)
                if settings.ai_cost_tracking_enabled and status != "cache_hit"
                else None
            )
            costs = (
                compute_costs(
                    input_tokens=input_tokens,
                    cached_input_tokens=cached_input_tokens,
                    output_tokens=output_tokens,
                    audio_input_seconds=audio_input_seconds,
                    audio_output_seconds=audio_output_seconds,
                    provider_reported_cost_usd=provider_reported_cost_usd,
                    pricing=pricing,
                )
                if settings.ai_cost_tracking_enabled
                else compute_costs()
            )
            inserted_id = session.scalar(
                insert(AIUsageLedgerRow)
                .values(
                    event_id=event_id or uuid4(),
                    logical_request_id=logical_request_id[:128],
                    provider_attempt_id=provider_attempt_id[:160],
                    learner_id=learner_id,
                    ticket_id=ticket_id,
                    module=module[:32],
                    task_type=task_type[:64],
                    provider=provider[:32] if provider else None,
                    model=model[:128] if model else None,
                    attempt_number=max(0, attempt_number),
                    input_tokens=input_tokens,
                    cached_input_tokens=cached_input_tokens,
                    output_tokens=output_tokens,
                    reasoning_tokens=reasoning_tokens,
                    total_tokens=total_tokens,
                    audio_input_seconds=audio_input_seconds,
                    audio_output_seconds=audio_output_seconds,
                    latency_ms=latency_ms,
                    status=status,
                    error_code=error_code[:64] if error_code else None,
                    cache_status=cache_status,
                    is_retry=is_retry,
                    is_fallback=is_fallback,
                    usage_source=resolved_source,
                    pricing_version=costs.pricing_version,
                    actual_cost_usd=costs.actual_cost_usd,
                    estimated_cost_usd=costs.estimated_cost_usd,
                    full_paid_cost_usd=costs.full_paid_cost_usd,
                    occurred_at=ts,
                    created_at=now,
                )
                .on_conflict_do_nothing()
                .returning(AIUsageLedgerRow.id)
            )
        return inserted_id is not None
    except Exception:
        _log.warning("finops.record_usage_failed task=%s status=%s", task_type, status)
        return False


def check_budget_status(
    scope: str = "global", target_key: str = "global", database: Database | None = None
) -> dict[str, Any]:
    """Observe-only budget status helper for future enforcement stage."""
    settings = get_settings()
    if not settings.ai_finops_enabled:
        return {"enabled": False, "kill_switch": False, "enforcement": False}
    try:
        db = database or get_database()
        with db.session() as session:
            limit = session.scalar(
                select(AIBudgetLimitRow).where(
                    AIBudgetLimitRow.scope == scope, AIBudgetLimitRow.target_key == target_key
                )
            )
            if limit is None:
                return {"enabled": False, "kill_switch": False, "enforcement": False}
            now = datetime.now(UTC)
            day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            month_start = day_start.replace(day=1)
            daily_used = session.scalar(
                select(func.coalesce(func.sum(AIUsageLedgerRow.estimated_cost_usd), 0)).where(
                    AIUsageLedgerRow.occurred_at >= day_start
                )
            )
            monthly_used = session.scalar(
                select(func.coalesce(func.sum(AIUsageLedgerRow.estimated_cost_usd), 0)).where(
                    AIUsageLedgerRow.occurred_at >= month_start
                )
            )
            return {
                "enabled": limit.enabled,
                "kill_switch": limit.emergency_kill_switch,
                "enforcement": settings.ai_budget_enforcement_enabled,
                "daily_limit_usd": limit.daily_limit_usd,
                "daily_used_usd": daily_used,
                "monthly_limit_usd": limit.monthly_limit_usd,
                "monthly_used_usd": monthly_used,
            }
    except Exception:
        return {"enabled": False, "kill_switch": False, "enforcement": False}
