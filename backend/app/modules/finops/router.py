"""Internal server-to-server FinOps telemetry ingestion (Stage R2).

Protected by existing Writing bridge secret (verify_bridge) — never public,
never accepts arbitrary client-controlled financial data.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.modules.finops.service import record_usage_attempt_with_outcome
from app.modules.writing.bridge import verify_bridge

router = APIRouter(prefix="/internal/finops", tags=["internal-finops"])


class UsageTelemetryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID | None = None
    logical_request_id: str = Field(min_length=1, max_length=128)
    provider_attempt_id: str = Field(min_length=1, max_length=160)
    learner_id: str | None = Field(default=None, max_length=100)
    ticket_id: UUID | None = None
    module: str = Field(min_length=1, max_length=32)
    task_type: str = Field(min_length=1, max_length=64)
    provider: str | None = Field(default=None, max_length=32)
    model: str | None = Field(default=None, max_length=128)
    attempt_number: int = Field(default=1, ge=0, le=20)
    input_tokens: int | None = Field(default=None, ge=0)
    cached_input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    reasoning_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    audio_input_seconds: Decimal | None = Field(default=None, ge=0)
    audio_output_seconds: Decimal | None = Field(default=None, ge=0)
    provider_reported_cost_usd: Decimal | None = Field(default=None, ge=0)
    latency_ms: int | None = Field(default=None, ge=0, le=600_000)
    status: Literal["success", "failure", "cache_hit", "skipped"]
    error_code: str | None = Field(default=None, max_length=64)
    cache_status: Literal[
        "miss", "personal_hit", "shared_hit", "single_flight_follower", "ineligible"
    ] = "miss"
    is_retry: bool = False
    is_fallback: bool = False
    occurred_at: datetime | None = None


@router.post("/usage", status_code=202, include_in_schema=False, dependencies=[Depends(verify_bridge)])
async def ingest_usage(body: UsageTelemetryIn, response: Response) -> dict[str, object]:
    response.headers["Cache-Control"] = "private, no-store"
    settings = get_settings()
    if not settings.ai_finops_enabled or not settings.ai_usage_tracking_enabled:
        return {"accepted": False, "outcome": "disabled", "reason": "disabled"}

    outcome = await run_in_threadpool(
        record_usage_attempt_with_outcome,
        event_id=body.event_id,
        logical_request_id=body.logical_request_id,
        provider_attempt_id=body.provider_attempt_id,
        learner_id=None,  # Never trust caller-supplied learner_id; resolve from ticket_id server-side.
        ticket_id=body.ticket_id,
        module=body.module,
        task_type=body.task_type,
        provider=body.provider,
        model=body.model,
        attempt_number=body.attempt_number,
        input_tokens=body.input_tokens,
        cached_input_tokens=body.cached_input_tokens,
        output_tokens=body.output_tokens,
        reasoning_tokens=body.reasoning_tokens,
        total_tokens=body.total_tokens,
        audio_input_seconds=body.audio_input_seconds,
        audio_output_seconds=body.audio_output_seconds,
        provider_reported_cost_usd=body.provider_reported_cost_usd,
        latency_ms=body.latency_ms,
        status=body.status,
        error_code=body.error_code,
        cache_status=body.cache_status,
        is_retry=body.is_retry,
        is_fallback=body.is_fallback,
        occurred_at=body.occurred_at,
        trust_supplied_learner_id=False,
    )
    if outcome == "persisted":
        return {"accepted": True, "outcome": "persisted"}
    if outcome == "duplicate":
        return {"accepted": True, "outcome": "duplicate", "reason": "duplicate"}
    if outcome == "disabled":
        return {"accepted": False, "outcome": "disabled", "reason": "disabled"}
    return {"accepted": False, "outcome": "rejected", "reason": outcome}
