"""Strict server-side owner authorization for /api/v1/admin/* (Stage R3.1).

Rules:
- ADMIN_ENABLED=false => deny (403 admin_disabled).
- Empty ADMIN_FIREBASE_UIDS => deny ALL (403 admin_not_configured).
- Missing/invalid Firebase bearer token => 401 unauthorized.
- Ordinary verified user not in allowlist => 403 admin_forbidden.
- Never trusts frontend email, UID, or role claims.
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials

from app.core.auth import bearer_scheme
from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.firebase_auth import verify_firebase_token


@dataclass(frozen=True)
class AdminIdentity:
    firebase_uid: str
    role: str = "owner"


def _allowlist(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def admin_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"


async def require_admin_owner(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> AdminIdentity:
    settings = get_settings()
    if not settings.admin_enabled:
        raise ForbiddenError("Admin API is disabled.", "admin_disabled")

    allowed = _allowlist(settings.admin_firebase_uids)
    if not allowed:
        raise ForbiddenError("Admin access is not configured.", "admin_not_configured")

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("A valid Firebase bearer token is required.", "unauthorized")

    token = credentials.credentials.strip()
    if not token or token.count(".") != 2 or len(token) > 16384:
        raise UnauthorizedError("A valid Firebase bearer token is required.", "unauthorized")

    firebase_uid = await run_in_threadpool(verify_firebase_token, token)
    if not any(hmac.compare_digest(firebase_uid, candidate) for candidate in allowed):
        raise ForbiddenError("Admin access denied.", "admin_forbidden")

    return AdminIdentity(firebase_uid=firebase_uid, role="owner")
