"""Internal read-only AI FinOps & Cache Economics aggregations (Stage R2 / R2.1).

No public admin endpoints are exposed in R2.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text

from app.core.config import get_settings
from app.db.database import Database


def compute_ai_overview(
    db: Database, since: datetime, until: datetime
) -> dict[str, Any]:
    """Compute logical requests, attempts, tokens, latency, cache, and cost coverage."""
    with db.session() as session:
        row = session.execute(
            text("""
                WITH req_outcomes AS (
                    SELECT
                        logical_request_id,
                        bool_or(status IN ('success', 'cache_hit')) AS succeeded
                    FROM ai_usage_ledger
                    WHERE occurred_at >= :since AND occurred_at < :until
                    GROUP BY logical_request_id
                )
                SELECT
                    COUNT(DISTINCT l.logical_request_id) AS logical_requests,
                    (SELECT COUNT(*) FROM req_outcomes WHERE succeeded) AS final_successful_requests,
                    COUNT(*) FILTER (WHERE l.status IN ('success', 'failure')) AS provider_attempts,
                    COUNT(*) FILTER (WHERE l.status = 'success') AS successful_attempts,
                    COUNT(*) FILTER (WHERE l.status = 'failure') AS failed_attempts,
                    COUNT(*) FILTER (WHERE l.is_retry) AS retry_attempts,
                    COUNT(*) FILTER (WHERE l.is_fallback) AS fallback_attempts,
                    COUNT(*) FILTER (WHERE l.cache_status = 'personal_hit') AS personal_cache_hits,
                    COUNT(*) FILTER (WHERE l.cache_status = 'shared_hit') AS shared_cache_hits,
                    COUNT(*) FILTER (WHERE l.cache_status = 'single_flight_follower') AS single_flight_followers,
                    COUNT(*) FILTER (WHERE l.status IN ('success', 'failure') AND l.usage_source = 'provider_reported') AS usage_reported_attempts,
                    COUNT(*) FILTER (WHERE l.status IN ('success', 'failure') AND l.usage_source = 'unavailable') AS unknown_usage_attempts,
                    COUNT(*) FILTER (WHERE l.status IN ('success', 'failure') AND l.full_paid_cost_usd IS NOT NULL) AS cost_covered_attempts,
                    COUNT(*) FILTER (WHERE l.status IN ('success', 'failure') AND l.full_paid_cost_usd IS NULL) AS unknown_cost_attempts,
                    SUM(l.input_tokens) AS input_tokens,
                    SUM(l.output_tokens) AS output_tokens,
                    SUM(l.cached_input_tokens) AS cached_input_tokens,
                    SUM(l.reasoning_tokens) AS reasoning_tokens,
                    SUM(l.actual_cost_usd) AS actual_cost_usd,
                    SUM(l.estimated_cost_usd) AS estimated_cost_usd,
                    SUM(l.full_paid_cost_usd) AS full_paid_cost_usd,
                    AVG(l.full_paid_cost_usd) FILTER (WHERE l.status = 'success' AND l.full_paid_cost_usd IS NOT NULL) AS avg_gen_paid_cost_usd,
                    PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY l.latency_ms)
                        FILTER (WHERE l.latency_ms IS NOT NULL) AS p50_latency_ms,
                    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY l.latency_ms)
                        FILTER (WHERE l.latency_ms IS NOT NULL) AS p95_latency_ms
                FROM ai_usage_ledger l
                WHERE l.occurred_at >= :since AND l.occurred_at < :until
            """),
            {"since": since, "until": until},
        ).mappings().one()

    logical = int(row["logical_requests"] or 0)
    final_ok = int(row["final_successful_requests"] or 0)
    attempts = int(row["provider_attempts"] or 0)
    reported = int(row["usage_reported_attempts"] or 0)
    cost_covered = int(row["cost_covered_attempts"] or 0)
    personal_hits = int(row["personal_cache_hits"] or 0)
    shared_hits = int(row["shared_cache_hits"] or 0)
    sf_followers = int(row["single_flight_followers"] or 0)
    avoided = personal_hits + shared_hits + sf_followers
    denom_cache = personal_hits + shared_hits + attempts

    avg_gen_cost = row["avg_gen_paid_cost_usd"]
    est_savings = (
        (avg_gen_cost * Decimal(avoided)).quantize(Decimal("0.00000001"))
        if avg_gen_cost is not None and avoided > 0
        else None
    )

    kzt_rate = Decimal(str(get_settings().ai_usd_to_kzt_rate or 0))
    est_usd = row["estimated_cost_usd"]
    total_tok = (
        (int(row["input_tokens"]) + int(row["output_tokens"]))
        if row["input_tokens"] is not None and row["output_tokens"] is not None
        else None
    )
    return {
        "logical_requests": logical,
        "final_successful_requests": final_ok,
        "final_request_success_rate": round(final_ok / logical, 4) if logical else None,
        "provider_attempts": attempts,
        "successful_attempts": int(row["successful_attempts"] or 0),
        "failed_attempts": int(row["failed_attempts"] or 0),
        "retry_rate": round(int(row["retry_attempts"] or 0) / attempts, 4) if attempts else None,
        "fallback_rate": round(int(row["fallback_attempts"] or 0) / attempts, 4) if attempts else None,
        "provider_success_rate": round(int(row["successful_attempts"] or 0) / attempts, 4) if attempts else None,
        "personal_cache_hits": personal_hits,
        "shared_cache_hits": shared_hits,
        "single_flight_followers": sf_followers,
        "avoided_generations": avoided,
        "personal_cache_hit_rate": round(personal_hits / denom_cache, 4) if denom_cache else None,
        "shared_cache_hit_rate": round(shared_hits / denom_cache, 4) if denom_cache else None,
        "overall_cache_hit_rate": round((personal_hits + shared_hits) / denom_cache, 4) if denom_cache else None,
        "usage_coverage_pct": round(reported / attempts * 100, 2) if attempts else None,
        "unknown_usage_attempts": int(row["unknown_usage_attempts"] or 0),
        "cost_coverage_pct": round(cost_covered / attempts * 100, 2) if attempts else None,
        "unknown_cost_attempts": int(row["unknown_cost_attempts"] or 0),
        "input_tokens": int(row["input_tokens"]) if row["input_tokens"] is not None else None,
        "output_tokens": int(row["output_tokens"]) if row["output_tokens"] is not None else None,
        "total_tokens": total_tok,
        "avg_tokens_per_request": round(total_tok / attempts, 1) if total_tok is not None and attempts else None,
        "cached_input_tokens": int(row["cached_input_tokens"]) if row["cached_input_tokens"] is not None else None,
        "reasoning_tokens": int(row["reasoning_tokens"]) if row["reasoning_tokens"] is not None else None,
        "actual_cost_usd": str(row["actual_cost_usd"]) if row["actual_cost_usd"] is not None else None,
        "estimated_cost_usd": str(est_usd) if est_usd is not None else None,
        "full_paid_cost_usd": str(row["full_paid_cost_usd"]) if row["full_paid_cost_usd"] is not None else None,
        "estimated_cost_savings_usd": str(est_savings) if est_savings is not None else None,
        "estimated_cost_kzt": str((est_usd * kzt_rate).quantize(Decimal("0.01"))) if est_usd is not None and kzt_rate > 0 else None,
        "p50_latency_ms": float(row["p50_latency_ms"]) if row["p50_latency_ms"] is not None else None,
        "p95_latency_ms": float(row["p95_latency_ms"]) if row["p95_latency_ms"] is not None else None,
    }


def compute_provider_breakdown(
    db: Database, since: datetime, until: datetime
) -> list[dict[str, Any]]:
    with db.session() as session:
        rows = session.execute(
            text("""
                SELECT
                    provider,
                    model,
                    COUNT(*) AS attempts,
                    COUNT(*) FILTER (WHERE status = 'success') AS successes,
                    COUNT(*) FILTER (WHERE status = 'failure') AS failures,
                    SUM(input_tokens) AS input_tokens,
                    SUM(output_tokens) AS output_tokens,
                    SUM(estimated_cost_usd) AS estimated_cost_usd,
                    SUM(full_paid_cost_usd) AS full_paid_cost_usd,
                    ROUND(AVG(latency_ms)) AS avg_latency_ms
                FROM ai_usage_ledger
                WHERE occurred_at >= :since AND occurred_at < :until
                  AND status IN ('success', 'failure')
                GROUP BY provider, model
                ORDER BY attempts DESC
            """),
            {"since": since, "until": until},
        ).mappings().all()
    return [
        {
            "provider": r["provider"],
            "model": r["model"],
            "attempts": int(r["attempts"]),
            "successes": int(r["successes"]),
            "failures": int(r["failures"]),
            "input_tokens": int(r["input_tokens"]) if r["input_tokens"] is not None else None,
            "output_tokens": int(r["output_tokens"]) if r["output_tokens"] is not None else None,
            "estimated_cost_usd": str(r["estimated_cost_usd"]) if r["estimated_cost_usd"] is not None else None,
            "full_paid_cost_usd": str(r["full_paid_cost_usd"]) if r["full_paid_cost_usd"] is not None else None,
            "avg_latency_ms": int(r["avg_latency_ms"]) if r["avg_latency_ms"] is not None else None,
        }
        for r in rows
    ]
