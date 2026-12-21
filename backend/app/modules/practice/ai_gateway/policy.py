"""Server-only release policy. Secure profiles never select unsigned generation."""

from app.core.config import get_settings

# Fits inside the existing 55-second proxy/browser budget. DB calls remain synchronous.
REVIEW_SECONDS = 48
TRANSPORT_SECONDS = 43
GENERATION_SECONDS = 42
CALLBACK_SECONDS = 3
PERSISTENCE_RESERVE_SECONDS = 2
PERSONAL_LEASE_SECONDS = 65
SHARED_LEASE_SECONDS = 50


def uses_gateway():
    s = get_settings()
    return s.ai_review_profile != "LEGACY_COMPAT" or s.internal_ai_gateway_enabled


def degraded():
    return get_settings().ai_review_profile == "SECURE_DEGRADED"
