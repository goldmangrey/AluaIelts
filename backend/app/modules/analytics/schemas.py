"""Strict Pydantic schemas for client analytics & attribution ingestion."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ClientEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    event_name: str = Field(min_length=1, max_length=64)
    anonymous_session_id: str | None = Field(default=None, max_length=64)
    session_id: str | None = Field(default=None, max_length=64)
    module: str | None = Field(default=None, max_length=32)
    occurred_at: datetime | None = None
    properties: dict[str, Any] = Field(default_factory=dict)


class AttributionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    utm_source: str | None = Field(default=None, max_length=64)
    utm_medium: str | None = Field(default=None, max_length=64)
    utm_campaign: str | None = Field(default=None, max_length=128)
    utm_content: str | None = Field(default=None, max_length=128)
    referrer_domain: str | None = Field(default=None, max_length=128)
    landing_path: str | None = Field(default=None, max_length=200)
    touched_at: datetime | None = None


class AnalyticsAck(BaseModel):
    accepted: bool
    reason: str | None = None
