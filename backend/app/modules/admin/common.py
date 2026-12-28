"""Unified period resolution and response metadata helpers (Asia/Almaty)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.core.exceptions import ValidationError

PeriodName = Literal["today", "yesterday", "7d", "30d", "90d", "custom"]


@dataclass(frozen=True)
class PeriodWindow:
    name: str
    date_from: date
    date_to: date
    prev_from: date
    prev_to: date
    since_utc: datetime
    until_utc: datetime
    prev_since_utc: datetime
    prev_until_utc: datetime
    timezone: str


def _tz() -> ZoneInfo:
    return ZoneInfo(get_settings().analytics_timezone or "Asia/Almaty")


def resolve_window(
    period: PeriodName = "30d",
    date_from: date | None = None,
    date_to: date | None = None,
    now_utc: datetime | None = None,
) -> PeriodWindow:
    tz = _tz()
    now = (now_utc or datetime.now(UTC)).astimezone(tz)
    today = now.date()

    if period == "today":
        d_from = d_to = today
    elif period == "yesterday":
        d_from = d_to = today - timedelta(days=1)
    elif period == "7d":
        d_from, d_to = today - timedelta(days=6), today
    elif period == "30d":
        d_from, d_to = today - timedelta(days=29), today
    elif period == "90d":
        d_from, d_to = today - timedelta(days=89), today
    else:
        if date_from is None or date_to is None:
            raise ValidationError("Both from and to dates are required for custom period.", "invalid_date_range")
        if date_to < date_from:
            raise ValidationError("End date must be on or after start date.", "invalid_date_range")
        if (date_to - date_from).days > 365:
            raise ValidationError("Date range cannot exceed 366 days.", "invalid_date_range")
        d_from, d_to = date_from, date_to

    span = (d_to - d_from).days + 1
    prev_to = d_from - timedelta(days=1)
    prev_from = prev_to - timedelta(days=span - 1)

    def _bounds(start_d: date, end_d: date) -> tuple[datetime, datetime]:
        s = datetime.combine(start_d, time.min, tzinfo=tz).astimezone(UTC)
        e = datetime.combine(end_d + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)
        return s, e

    s_utc, u_utc = _bounds(d_from, d_to)
    ps_utc, pu_utc = _bounds(prev_from, prev_to)
    return PeriodWindow(
        name=period,
        date_from=d_from,
        date_to=d_to,
        prev_from=prev_from,
        prev_to=prev_to,
        since_utc=s_utc,
        until_utc=u_utc,
        prev_since_utc=ps_utc,
        prev_until_utc=pu_utc,
        timezone=str(tz),
    )


def safe_delta(current: int | float | None, previous: int | float | None) -> dict[str, int | float | None]:
    if current is None or previous is None:
        return {"delta": None, "pct_change": None}
    delta = current - previous
    pct = round((delta / previous) * 100.0, 2) if previous != 0 else None
    return {"delta": delta, "pct_change": pct}


def meta_block(window: PeriodWindow, data_status: str = "live") -> dict[str, object]:
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "timezone": window.timezone,
        "period": window.name,
        "from": window.date_from.isoformat(),
        "to": window.date_to.isoformat(),
        "previous_from": window.prev_from.isoformat(),
        "previous_to": window.prev_to.isoformat(),
        "data_status": data_status,
    }
