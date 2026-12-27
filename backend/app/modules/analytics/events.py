"""Event taxonomy, ownership boundaries, and property sanitization."""

from __future__ import annotations

import json
import re
from typing import Any

EVENT_VERSION = 1

# Authoritative server-side events (clients can NEVER emit these).
SERVER_AUTHORITATIVE_EVENTS: frozenset[str] = frozenset(
    {
        "user_registered",
        "reading_test_started",
        "reading_test_completed",
        "listening_test_started",
        "listening_test_completed",
        "writing_attempt_created",
        "writing_submitted",
        "writing_assessment_started",
        "writing_assessment_completed",
        "writing_assessment_failed",
        "ai_review_requested",
        "ai_review_completed",
        "ai_review_failed",
        # Reserved for future stages (not emitted in Stage 6B.1):
        "speaking_interest_registered",
        "speaking_session_started",
        "speaking_session_completed",
        "quota_reached",
        "paywall_viewed",
        "checkout_started",
        "payment_succeeded",
        "refund_processed",
    }
)

# Strict whitelist of events the browser client is allowed to send.
CLIENT_ALLOWED_EVENTS: frozenset[str] = frozenset(
    {
        "reading_review_opened",
        "listening_review_opened",
        "listening_play_moment_used",
        "listening_loop_moment_used",
        "speaking_page_viewed",
    }
)

ALL_EVENTS: frozenset[str] = SERVER_AUTHORITATIVE_EVENTS | CLIENT_ALLOWED_EVENTS

NORMALIZED_ERROR_CODES: frozenset[str] = frozenset(
    {
        "invalid_response",
        "rate_limited",
        "provider_unavailable",
        "timeout",
        "validation_failed",
        "internal_error",
    }
)

CACHE_OUTCOMES: frozenset[str] = frozenset(
    {"personal_hit", "shared_hit", "generated", "unknown"}
)

ACTIVITY_COLUMNS: frozenset[str] = frozenset(
    {
        "reading_started_count",
        "reading_completed_count",
        "listening_started_count",
        "listening_completed_count",
        "writing_submitted_count",
        "writing_assessed_count",
        "speaking_completed_count",
        "ai_review_completed_count",
    }
)

# Allowed property keys per product analytics policy. Anything outside is dropped.
ALLOWED_PROPERTIES: frozenset[str] = frozenset(
    {
        "exam_id",
        "task_id",
        "attempt_id",
        "question_id",
        "question_number",
        "module",
        "part",
        "word_count",
        "band_score",
        "raw_score",
        "total_questions",
        "status",
        "error_code",
        "cache_outcome",
        "provider",
        "model",
        "verified_google",
        "reused_draft",
        "page_path",
        "backfill",
    }
)

# Explicit blocklist defense-in-depth for sensitive data.
FORBIDDEN_PROPERTY_SUBSTRINGS = (
    "email",
    "phone",
    "token",
    "secret",
    "password",
    "authorization",
    "cookie",
    "essay",
    "prompt",
    "response",
    "transcript",
    "audio",
    "ip",
    "name",
)

_SAFE_TOKEN_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,127}$")
MAX_PROPERTIES_BYTES = 3500


def normalize_error_code(raw: str | None) -> str:
    if not raw:
        return "internal_error"
    low = raw.strip().lower()
    if low in NORMALIZED_ERROR_CODES:
        return low
    if "rate" in low or "429" in low:
        return "rate_limited"
    if "timeout" in low or "timed_out" in low or "504" in low:
        return "timeout"
    if "invalid" in low or "json" in low:
        return "invalid_response"
    if "valid" in low:
        return "validation_failed"
    if "provider" in low or "unavailable" in low or "transport" in low or "503" in low:
        return "provider_unavailable"
    return "internal_error"


def sanitize_properties(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or key not in ALLOWED_PROPERTIES:
            continue
        low_key = key.lower()
        if any(bad in low_key for bad in FORBIDDEN_PROPERTY_SUBSTRINGS):
            continue
        if value is None or isinstance(value, (bool, int)):
            out[key] = value
        elif isinstance(value, float):
            if value == value and abs(value) < 1e9:
                out[key] = round(value, 4)
        elif isinstance(value, str):
            trimmed = value.strip()[:128]
            if trimmed:
                out[key] = trimmed
    encoded = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > MAX_PROPERTIES_BYTES:
        return {}
    return out


def normalize_utm_value(value: str | None, max_len: int = 64) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip().lower()[:max_len]
    if not cleaned or not _SAFE_TOKEN_RE.match(cleaned):
        return None
    return cleaned


def normalize_referrer_domain(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip().lower().removeprefix("www.")[:128]
    if not cleaned or "/" in cleaned or "?" in cleaned or "@" in cleaned:
        return None
    if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,24}", cleaned):
        return None
    return cleaned


def normalize_landing_path(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    # Strip query string and fragment unconditionally.
    path = value.split("?", 1)[0].split("#", 1)[0].strip()
    if not path.startswith("/"):
        return None
    path = path[:200]
    if any(ord(c) < 32 or ord(c) == 127 for c in path):
        return None
    return path
