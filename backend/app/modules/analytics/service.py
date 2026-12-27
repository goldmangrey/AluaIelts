"""Failure-isolated product analytics service (Stage 6B.1 / 6B.1.1).

All public helpers are best-effort and open their own short DB session so an
analytics error can NEVER roll back or fail a core learning/auth transaction.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.db.database import Database, get_database
from app.modules.analytics.events import (
    ACTIVITY_COLUMNS,
    ALL_EVENTS,
    EVENT_VERSION,
    normalize_landing_path,
    normalize_referrer_domain,
    normalize_utm_value,
    sanitize_properties,
)
from app.modules.analytics.models import (
    AnalyticsEventRow,
    UserActivityDailyRow,
    UserAttributionRow,
)

_log = logging.getLogger(__name__)
_MAX_CLIENT_PAST = timedelta(hours=24)
_MAX_CLIENT_FUTURE = timedelta(minutes=5)


def _utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def clamp_client_timestamp(value: datetime | None, now: datetime | None = None) -> datetime:
    """Never trust arbitrary occurred_at timestamps from untrusted clients."""
    server_now = _utc(now)
    if value is None:
        return server_now
    candidate = _utc(value)
    if candidate < server_now - _MAX_CLIENT_PAST or candidate > server_now + _MAX_CLIENT_FUTURE:
        return server_now
    return candidate


def _business_date(ts: datetime):
    tz_name = get_settings().analytics_timezone or "Asia/Almaty"
    return ts.astimezone(ZoneInfo(tz_name)).date()


def track_event(
    event_name: str,
    *,
    source: Literal["server", "web"] = "server",
    learner_id: str | None = None,
    anonymous_session_id: str | None = None,
    session_id: str | None = None,
    module: str | None = None,
    occurred_at: datetime | None = None,
    properties: dict[str, Any] | None = None,
    event_id: UUID | None = None,
    deduplication_key: str | None = None,
    database: Database | None = None,
) -> bool:
    """Insert one sanitized analytics event (best-effort, idempotent).

    Returns True ONLY when a new row was actually inserted into analytics_events.
    Returns False when disabled, invalid, deduplicated (conflict), or on DB failure.
    """
    settings = get_settings()
    if not settings.analytics_enabled:
        return False
    if event_name not in ALL_EVENTS:
        _log.warning("analytics.unknown_event_dropped event=%s", event_name[:64])
        return False

    now = datetime.now(UTC)
    ts = clamp_client_timestamp(occurred_at, now) if source == "web" else _utc(occurred_at)
    clean_props = sanitize_properties(properties)
    clean_dedup = deduplication_key.strip()[:160] if deduplication_key else None
    clean_module = module.strip().lower()[:32] if module else None

    try:
        db = database or get_database()
        with db.session() as session:
            stmt = (
                insert(AnalyticsEventRow)
                .values(
                    event_id=event_id or uuid4(),
                    event_name=event_name,
                    event_version=EVENT_VERSION,
                    learner_id=learner_id,
                    anonymous_session_id=(
                        anonymous_session_id[:64] if anonymous_session_id else None
                    ),
                    session_id=session_id[:64] if session_id else None,
                    module=clean_module,
                    source=source,
                    occurred_at=ts,
                    received_at=now,
                    properties=clean_props,
                    deduplication_key=clean_dedup,
                )
                .on_conflict_do_nothing()
                .returning(AnalyticsEventRow.id)
            )
            inserted_id = session.scalar(stmt)
        return inserted_id is not None
    except Exception:
        # Failure isolation: never propagate analytics failures or sensitive payloads.
        _log.warning("analytics.track_event_failed event=%s source=%s", event_name, source)
        return False


def record_activity(
    learner_id: str,
    activity_column: str,
    *,
    occurred_at: datetime | None = None,
    increment: int = 1,
    database: Database | None = None,
) -> bool:
    """Atomically increment one daily real-learning activity counter (Asia/Almaty)."""
    settings = get_settings()
    if not settings.analytics_enabled:
        return False
    if not learner_id or activity_column not in ACTIVITY_COLUMNS or increment < 1:
        return False

    ts = _utc(occurred_at)
    day = _business_date(ts)
    now = datetime.now(UTC)

    try:
        db = database or get_database()
        with db.session() as session:
            insert_values: dict[str, Any] = {
                "learner_id": learner_id,
                "activity_date": day,
                "first_activity_at": ts,
                "last_activity_at": ts,
                "updated_at": now,
                activity_column: increment,
            }
            col = getattr(UserActivityDailyRow, activity_column)
            stmt = (
                insert(UserActivityDailyRow)
                .values(**insert_values)
                .on_conflict_do_update(
                    index_elements=[
                        UserActivityDailyRow.learner_id,
                        UserActivityDailyRow.activity_date,
                    ],
                    set_={
                        activity_column: col + increment,
                        "first_activity_at": func.least(
                            UserActivityDailyRow.first_activity_at, ts
                        ),
                        "last_activity_at": func.greatest(
                            UserActivityDailyRow.last_activity_at, ts
                        ),
                        "updated_at": now,
                    },
                )
            )
            session.execute(stmt)
        return True
    except Exception:
        _log.warning("analytics.record_activity_failed col=%s", activity_column)
        return False


def track_event_and_activity(
    event_name: str,
    activity_column: str,
    *,
    learner_id: str,
    module: str | None = None,
    occurred_at: datetime | None = None,
    properties: dict[str, Any] | None = None,
    deduplication_key: str | None = None,
    database: Database | None = None,
) -> bool:
    """Record an authoritative server event AND increment daily activity atomically.

    Guarantees that if the event is rejected as a duplicate (ON CONFLICT DO NOTHING),
    user_activity_daily is NEVER double-incremented. Uses a single short DB session
    so it does not consume two connections from a small pool.
    """
    settings = get_settings()
    if not settings.analytics_enabled:
        return False
    if event_name not in ALL_EVENTS or not learner_id or activity_column not in ACTIVITY_COLUMNS:
        return False

    now = datetime.now(UTC)
    ts = _utc(occurred_at)
    day = _business_date(ts)
    clean_props = sanitize_properties(properties)
    clean_dedup = deduplication_key.strip()[:160] if deduplication_key else None
    clean_module = module.strip().lower()[:32] if module else None

    try:
        db = database or get_database()
        with db.session() as session:
            inserted_id = session.scalar(
                insert(AnalyticsEventRow)
                .values(
                    event_id=uuid4(),
                    event_name=event_name,
                    event_version=EVENT_VERSION,
                    learner_id=learner_id,
                    module=clean_module,
                    source="server",
                    occurred_at=ts,
                    received_at=now,
                    properties=clean_props,
                    deduplication_key=clean_dedup,
                )
                .on_conflict_do_nothing()
                .returning(AnalyticsEventRow.id)
            )
            if inserted_id is None:
                return False

            col = getattr(UserActivityDailyRow, activity_column)
            session.execute(
                insert(UserActivityDailyRow)
                .values(
                    learner_id=learner_id,
                    activity_date=day,
                    first_activity_at=ts,
                    last_activity_at=ts,
                    updated_at=now,
                    **{activity_column: 1},
                )
                .on_conflict_do_update(
                    index_elements=[
                        UserActivityDailyRow.learner_id,
                        UserActivityDailyRow.activity_date,
                    ],
                    set_={
                        activity_column: col + 1,
                        "first_activity_at": func.least(
                            UserActivityDailyRow.first_activity_at, ts
                        ),
                        "last_activity_at": func.greatest(
                            UserActivityDailyRow.last_activity_at, ts
                        ),
                        "updated_at": now,
                    },
                )
            )
        return True
    except Exception:
        _log.warning("analytics.track_event_and_activity_failed event=%s", event_name)
        return False


def capture_attribution(
    learner_id: str,
    *,
    utm_source: str | None = None,
    utm_medium: str | None = None,
    utm_campaign: str | None = None,
    utm_content: str | None = None,
    referrer_domain: str | None = None,
    landing_path: str | None = None,
    touched_at: datetime | None = None,
    database: Database | None = None,
) -> bool:
    """Persist first-touch (immutable) and last-touch attribution for an authenticated user.

    Rules:
    - First-touch is written once and never overwritten by subsequent visits.
    - A direct/unknown visit never overwrites a known campaign/organic last-touch source.
    - Historical unknown records are represented explicitly as 'unknown', never invented.
    """
    settings = get_settings()
    if not settings.analytics_enabled or not settings.analytics_attribution_enabled:
        return False
    if not learner_id:
        return False

    norm_source = normalize_utm_value(utm_source, 64)
    norm_medium = normalize_utm_value(utm_medium, 64)
    norm_campaign = normalize_utm_value(utm_campaign, 128)
    norm_content = normalize_utm_value(utm_content, 128)
    norm_ref = normalize_referrer_domain(referrer_domain)
    norm_path = normalize_landing_path(landing_path)

    effective_source = norm_source or ("direct" if norm_path and not norm_ref else "unknown")
    is_non_direct = effective_source not in {"direct", "unknown"}

    now = datetime.now(UTC)
    ts = clamp_client_timestamp(touched_at, now)

    try:
        db = database or get_database()
        with db.session() as session:
            existing = session.scalar(
                select(UserAttributionRow)
                .where(UserAttributionRow.learner_id == learner_id)
                .with_for_update()
            )
            if existing is None:
                session.add(
                    UserAttributionRow(
                        learner_id=learner_id,
                        first_touch_at=ts,
                        first_touch_source=effective_source,
                        first_touch_medium=norm_medium,
                        first_touch_campaign=norm_campaign,
                        first_touch_content=norm_content,
                        last_touch_at=ts,
                        last_touch_source=effective_source,
                        last_touch_medium=norm_medium,
                        last_touch_campaign=norm_campaign,
                        last_touch_content=norm_content,
                        referrer_domain=norm_ref,
                        landing_path=norm_path,
                        created_at=now,
                        updated_at=now,
                    )
                )
            else:
                # Never let a direct/unknown touch overwrite a known acquisition source.
                existing_is_known = existing.last_touch_source not in {"direct", "unknown"}
                if is_non_direct or not existing_is_known:
                    existing.last_touch_at = ts
                    existing.last_touch_source = effective_source
                    existing.last_touch_medium = norm_medium
                    existing.last_touch_campaign = norm_campaign
                    existing.last_touch_content = norm_content
                    if norm_ref and not existing.referrer_domain:
                        existing.referrer_domain = norm_ref
                    existing.updated_at = now
        return True
    except Exception:
        _log.warning("analytics.capture_attribution_failed")
        return False
