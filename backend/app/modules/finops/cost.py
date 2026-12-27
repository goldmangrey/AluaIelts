"""Exact Decimal-only AI Cost Engine (Stage R2 / R2.1).

Rules:
- Never uses floating point for financial math.
- actual_cost_usd: ONLY provider-reported billed cost (NULL if unavailable).
- estimated_cost_usd: known billed/paid rate estimate; NULL if is_free_tier=True
  and we cannot verify whether the free quota covered this specific call.
- full_paid_cost_usd: hypothetical paid cost assuming no free quotas apply.
- cached_input_tokens are subtracted from billable input_tokens (no double count).
- reasoning_tokens are NOT added on top of output_tokens (already included).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

_ONE_MILLION = Decimal("1000000")
_QUANT = Decimal("0.00000001")


@dataclass(frozen=True)
class PricingSnapshot:
    pricing_version: str
    input_per_1m_usd: Decimal | None = None
    cached_input_per_1m_usd: Decimal | None = None
    output_per_1m_usd: Decimal | None = None
    audio_input_per_sec_usd: Decimal | None = None
    audio_output_per_sec_usd: Decimal | None = None
    is_free_tier: bool = False


@dataclass(frozen=True)
class CostBreakdown:
    actual_cost_usd: Decimal | None
    estimated_cost_usd: Decimal | None
    full_paid_cost_usd: Decimal | None
    pricing_version: str | None


def _d(value: Decimal | int | None) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    return Decimal(value)


def _q(value: Decimal) -> Decimal:
    return value.quantize(_QUANT, rounding=ROUND_HALF_UP)


def compute_costs(
    *,
    input_tokens: int | None = None,
    cached_input_tokens: int | None = None,
    output_tokens: int | None = None,
    audio_input_seconds: Decimal | None = None,
    audio_output_seconds: Decimal | None = None,
    provider_reported_cost_usd: Decimal | None = None,
    pricing: PricingSnapshot | None = None,
) -> CostBreakdown:
    actual = _q(provider_reported_cost_usd) if provider_reported_cost_usd is not None else None
    if pricing is None:
        return CostBreakdown(
            actual_cost_usd=actual,
            estimated_cost_usd=actual,
            full_paid_cost_usd=None,
            pricing_version=None,
        )

    full_paid = Decimal("0")
    has_component = False

    if input_tokens is not None and pricing.input_per_1m_usd is not None:
        cached = min(max(cached_input_tokens or 0, 0), max(input_tokens, 0))
        billable_input = max(input_tokens - cached, 0)
        full_paid += (Decimal(billable_input) / _ONE_MILLION) * pricing.input_per_1m_usd
        if cached > 0:
            cached_rate = (
                pricing.cached_input_per_1m_usd
                if pricing.cached_input_per_1m_usd is not None
                else pricing.input_per_1m_usd
            )
            full_paid += (Decimal(cached) / _ONE_MILLION) * cached_rate
        has_component = True

    if output_tokens is not None and pricing.output_per_1m_usd is not None:
        full_paid += (Decimal(max(output_tokens, 0)) / _ONE_MILLION) * pricing.output_per_1m_usd
        has_component = True

    ain_sec = _d(audio_input_seconds)
    if ain_sec is not None and pricing.audio_input_per_sec_usd is not None:
        full_paid += max(ain_sec, Decimal("0")) * pricing.audio_input_per_sec_usd
        has_component = True

    aout_sec = _d(audio_output_seconds)
    if aout_sec is not None and pricing.audio_output_per_sec_usd is not None:
        full_paid += max(aout_sec, Decimal("0")) * pricing.audio_output_per_sec_usd
        has_component = True

    if not has_component:
        return CostBreakdown(
            actual_cost_usd=actual,
            estimated_cost_usd=actual,
            full_paid_cost_usd=None,
            pricing_version=pricing.pricing_version,
        )

    full_paid_q = _q(full_paid)
    # Never assume free-tier call cost $0 without knowing quota state.
    estimated_q = actual if pricing.is_free_tier else full_paid_q
    return CostBreakdown(
        actual_cost_usd=actual,
        estimated_cost_usd=estimated_q,
        full_paid_cost_usd=full_paid_q,
        pricing_version=pricing.pricing_version,
    )
