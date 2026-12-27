"""Client ingestion endpoints for Stage 6B.1 analytics (strictly whitelisted).

Admin / reporting endpoints are intentionally deferred to Stage 6B.3.
"""

from __future__ import annotations

from collections import OrderedDict, deque
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from fastapi.concurrency import run_in_threadpool

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError, ValidationError
from app.modules.analytics.events import CLIENT_ALLOWED_EVENTS
from app.modules.analytics.schemas import AnalyticsAck, AttributionIn, ClientEventIn
from app.modules.analytics.service import capture_attribution, track_event

router = APIRouter(prefix="/analytics", tags=["analytics"])

# Bounded process-local flood guard for client event beacons.
_rate_buckets: OrderedDict[str, deque[float]] = OrderedDict()
_rate_lock = Lock()
_MAX_EVENTS_PER_MINUTE = 60


def _allow_rate(key: str) -> bool:
    now = monotonic()
    with _rate_lock:
        bucket = _rate_buckets.pop(key, deque())
        while bucket and bucket[0] <= now - 60:
            bucket.popleft()
        _rate_buckets[key] = bucket
        if len(_rate_buckets) > 5000:
            _rate_buckets.popitem(last=False)
        if len(bucket) >= _MAX_EVENTS_PER_MINUTE:
            return False
        bucket.append(now)
        return True


def _resolve_optional_uid(authorization: str | None) -> str | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    if not token or token.count(".") != 2 or len(token) > 16384:
        return None
    settings = get_settings()
    if not settings.firebase_auth_enabled:
        return None
    try:
        from app.core.firebase_auth import verify_firebase_token
        from app.db.database import get_database
        from app.db.models import FirebaseIdentityRow

        firebase_uid = verify_firebase_token(token)
        with get_database().session() as session:
            row = session.get(FirebaseIdentityRow, firebase_uid)
            return row.learner_id if row else None
    except Exception:
        return None


@router.post("/events", response_model=AnalyticsAck, status_code=202)
async def ingest_client_event(
    body: ClientEventIn,
    response: Response,
    authorization: Annotated[str | None, Header()] = None,
) -> AnalyticsAck:
    response.headers["Cache-Control"] = "no-store"
    settings = get_settings()
    if not settings.analytics_enabled or not settings.analytics_client_events_enabled:
        return AnalyticsAck(accepted=False, reason="disabled")

    if body.event_name not in CLIENT_ALLOWED_EVENTS:
        raise ValidationError("Event is not allowed from client.", "event_not_allowed")

    rate_key = f"anon:{body.anonymous_session_id or 'global'}"
    if not _allow_rate(rate_key):
        return AnalyticsAck(accepted=False, reason="rate_limited")

    # Never trust learner_id from request body — resolve strictly from bearer token if present.
    learner_id = await run_in_threadpool(_resolve_optional_uid, authorization)
    accepted = await run_in_threadpool(
        track_event,
        body.event_name,
        source="web",
        learner_id=learner_id,
        anonymous_session_id=body.anonymous_session_id,
        session_id=body.session_id,
        module=body.module,
        occurred_at=body.occurred_at,
        properties=body.properties,
        event_id=body.event_id,
    )
    return AnalyticsAck(accepted=accepted, reason=None if accepted else "dropped")


@router.post("/attribution", response_model=AnalyticsAck, status_code=202)
async def ingest_attribution(
    body: AttributionIn,
    response: Response,
    identity: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AnalyticsAck:
    response.headers["Cache-Control"] = "private, no-store"
    settings = get_settings()
    if not settings.analytics_enabled or not settings.analytics_attribution_enabled:
        return AnalyticsAck(accepted=False, reason="disabled")
    if not identity.uid:
        raise UnauthorizedError("Authentication required.")

    accepted = await run_in_threadpool(
        capture_attribution,
        identity.uid,
        utm_source=body.utm_source,
        utm_medium=body.utm_medium,
        utm_campaign=body.utm_campaign,
        utm_content=body.utm_content,
        referrer_domain=body.referrer_domain,
        landing_path=body.landing_path,
        touched_at=body.touched_at,
    )
    return AnalyticsAck(accepted=accepted, reason=None if accepted else "dropped")
