"""Idempotent aggregate-only Firebase user metrics snapshot collector (Stage R3).

Run locally or via scheduled timer after owner approval. Dry-run by default:
never prints raw Firebase UIDs, emails, phone numbers, or other PII.

Usage:
    python -m app.modules.admin.firebase_snapshot            # dry-run (default)
    python -m app.modules.admin.firebase_snapshot --apply    # upsert today's snapshot
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from firebase_admin import auth as fb_auth
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.core.firebase_auth import firebase_app
from app.db.database import get_database
from app.modules.admin.models import FirebaseMetricsSnapshotRow


def collect_snapshot(*, apply: bool = False) -> dict[str, object]:
    """Read Firebase Admin list_users() aggregates and reconcile in memory against PG."""
    app = firebase_app()
    db = get_database()
    with db.session() as session:
        backend_uids = set(
            session.scalars(text("SELECT firebase_uid FROM firebase_identities")).all()
        )

    firebase_uids: set[str] = set()
    enabled_users = 0
    disabled_users = 0
    email_verified_users = 0
    providers: Counter[str] = Counter()

    page = fb_auth.list_users(app=app)
    while page:
        for user in page.users:
            uid = user.uid
            firebase_uids.add(uid)
            if user.disabled:
                disabled_users += 1
            else:
                enabled_users += 1
            if user.email_verified:
                email_verified_users += 1
            if user.provider_data:
                for p in user.provider_data:
                    providers[str(p.provider_id)] += 1
            else:
                providers["no_provider_data"] += 1
        page = page.get_next_page()

    matched = len(firebase_uids & backend_uids)
    fb_only = len(firebase_uids - backend_uids)
    now_utc = datetime.now(UTC)
    tz = ZoneInfo(get_settings().analytics_timezone or "Asia/Almaty")
    snapshot_date = now_utc.astimezone(tz).date()

    summary: dict[str, object] = {
        "snapshot_date": snapshot_date.isoformat(),
        "total_firebase_users": len(firebase_uids),
        "enabled_users": enabled_users,
        "disabled_users": disabled_users,
        "email_verified_users": email_verified_users,
        "matched_backend_users": matched,
        "firebase_only_users": fb_only,
        "providers": dict(sorted(providers.items())),
        "applied": apply,
    }

    if apply:
        with db.session() as session:
            stmt = insert(FirebaseMetricsSnapshotRow).values(
                snapshot_date=snapshot_date,
                total_firebase_users=len(firebase_uids),
                enabled_users=enabled_users,
                disabled_users=disabled_users,
                email_verified_users=email_verified_users,
                matched_backend_users=matched,
                firebase_only_users=fb_only,
                providers=dict(sorted(providers.items())),
                captured_at=now_utc,
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=[FirebaseMetricsSnapshotRow.snapshot_date],
                set_={
                    "total_firebase_users": stmt.excluded.total_firebase_users,
                    "enabled_users": stmt.excluded.enabled_users,
                    "disabled_users": stmt.excluded.disabled_users,
                    "email_verified_users": stmt.excluded.email_verified_users,
                    "matched_backend_users": stmt.excluded.matched_backend_users,
                    "firebase_only_users": stmt.excluded.firebase_only_users,
                    "providers": stmt.excluded.providers,
                    "captured_at": stmt.excluded.captured_at,
                },
            )
            session.execute(stmt)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect aggregate Firebase user metrics snapshot.")
    parser.add_argument("--apply", action="store_true", help="Write snapshot into PostgreSQL.")
    args = parser.parse_args()
    print(json.dumps(collect_snapshot(apply=args.apply), indent=2))


if __name__ == "__main__":
    main()
