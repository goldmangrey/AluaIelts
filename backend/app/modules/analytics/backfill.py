"""Idempotent historical backfill into user_activity_daily & analytics_events.

Safe by design:
- Defaults to dry_run=True.
- Never invents UTM sources, page views, cache hits, tokens, or speaking duration.
- Re-running produces identical aggregates without duplicating rows.
- Does NOT run automatically against production.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import text

from app.core.config import get_settings
from app.db.database import Database, get_database


@dataclass
class BackfillReport:
    dry_run: bool
    date_from: str | None
    date_to: str | None
    timezone: str
    registrations_seen: int = 0
    activity_rows_seen: int = 0
    activity_rows_written: int = 0
    registration_events_written: int = 0


def run_backfill(
    db: Database,
    *,
    dry_run: bool = True,
    date_from: date | None = None,
    date_to: date | None = None,
) -> BackfillReport:
    tz = get_settings().analytics_timezone or "Asia/Almaty"
    report = BackfillReport(
        dry_run=dry_run,
        date_from=date_from.isoformat() if date_from else None,
        date_to=date_to.isoformat() if date_to else None,
        timezone=tz,
    )

    date_filter = ""
    params: dict = {"tz": tz}
    if date_from is not None:
        date_filter += " AND activity_date >= :date_from"
        params["date_from"] = date_from
    if date_to is not None:
        date_filter += " AND activity_date <= :date_to"
        params["date_to"] = date_to

    reg_filter = ""
    if date_from is not None:
        reg_filter += " AND (created_at AT TIME ZONE :tz)::date >= :date_from"
    if date_to is not None:
        reg_filter += " AND (created_at AT TIME ZONE :tz)::date <= :date_to"

    with db.session() as session:
        rows = session.execute(
            text(f"""
                WITH events AS (
                    SELECT learner_id, created_at AS ts,
                        (created_at AT TIME ZONE :tz)::date AS activity_date,
                        1 AS rs, 0 AS rc, 0 AS ls, 0 AS lc, 0 AS ws, 0 AS wa, 0 AS sc, 0 AS ai
                    FROM reading_attempts
                    UNION ALL
                    SELECT learner_id, submitted_at,
                        (submitted_at AT TIME ZONE :tz)::date,
                        0, 1, 0, 0, 0, 0, 0, 0
                    FROM reading_attempts WHERE submitted_at IS NOT NULL
                    UNION ALL
                    SELECT learner_id, started_at,
                        (started_at AT TIME ZONE :tz)::date,
                        0, 0, 1, 0, 0, 0, 0, 0
                    FROM listening_attempts
                    UNION ALL
                    SELECT learner_id, submitted_at,
                        (submitted_at AT TIME ZONE :tz)::date,
                        0, 0, 0, 1, 0, 0, 0, 0
                    FROM listening_attempts WHERE submitted_at IS NOT NULL
                    UNION ALL
                    SELECT owner, COALESCE(completed_at, updated_at),
                        (COALESCE(completed_at, updated_at) AT TIME ZONE :tz)::date,
                        0, 0, 0, 0, 1, 0, 0, 0
                    FROM writing_attempts
                    WHERE status = 'submitted' OR completed_at IS NOT NULL
                    UNION ALL
                    SELECT owner, COALESCE(completed_at, updated_at),
                        (COALESCE(completed_at, updated_at) AT TIME ZONE :tz)::date,
                        0, 0, 0, 0, 0, 1, 0, 0
                    FROM writing_attempts WHERE assessment IS NOT NULL
                    UNION ALL
                    SELECT owner, completed_at,
                        (completed_at AT TIME ZONE :tz)::date,
                        0, 0, 0, 0, 0, 0, 1, 0
                    FROM speaking_attempts WHERE completed_at IS NOT NULL
                    UNION ALL
                    SELECT owner, created_at,
                        (created_at AT TIME ZONE :tz)::date,
                        0, 0, 0, 0, 0, 0, 0, 1
                    FROM practice_saved_reviews
                )
                SELECT
                    learner_id,
                    activity_date,
                    MIN(ts) AS first_activity_at,
                    MAX(ts) AS last_activity_at,
                    SUM(rs)::int AS reading_started_count,
                    SUM(rc)::int AS reading_completed_count,
                    SUM(ls)::int AS listening_started_count,
                    SUM(lc)::int AS listening_completed_count,
                    SUM(ws)::int AS writing_submitted_count,
                    SUM(wa)::int AS writing_assessed_count,
                    SUM(sc)::int AS speaking_completed_count,
                    SUM(ai)::int AS ai_review_completed_count
                FROM events
                WHERE learner_id IS NOT NULL {date_filter}
                GROUP BY learner_id, activity_date
            """),
            params,
        ).mappings().all()
        report.activity_rows_seen = len(rows)

        regs = session.execute(
            text(f"""
                SELECT learner_id, created_at
                FROM firebase_identities
                WHERE true {reg_filter}
            """),
            params,
        ).mappings().all()
        report.registrations_seen = len(regs)

        if dry_run:
            return report

        now = datetime.now(timezone.utc)
        for r in rows:
            session.execute(
                text("""
                    INSERT INTO user_activity_daily (
                        learner_id, activity_date, first_activity_at, last_activity_at,
                        reading_started_count, reading_completed_count,
                        listening_started_count, listening_completed_count,
                        writing_submitted_count, writing_assessed_count,
                        speaking_completed_count, ai_review_completed_count, updated_at
                    ) VALUES (
                        :learner_id, :activity_date, :first_activity_at, :last_activity_at,
                        :reading_started_count, :reading_completed_count,
                        :listening_started_count, :listening_completed_count,
                        :writing_submitted_count, :writing_assessed_count,
                        :speaking_completed_count, :ai_review_completed_count, :updated_at
                    )
                    ON CONFLICT (learner_id, activity_date) DO UPDATE SET
                        first_activity_at = LEAST(user_activity_daily.first_activity_at, EXCLUDED.first_activity_at),
                        last_activity_at = GREATEST(user_activity_daily.last_activity_at, EXCLUDED.last_activity_at),
                        reading_started_count = EXCLUDED.reading_started_count,
                        reading_completed_count = EXCLUDED.reading_completed_count,
                        listening_started_count = EXCLUDED.listening_started_count,
                        listening_completed_count = EXCLUDED.listening_completed_count,
                        writing_submitted_count = EXCLUDED.writing_submitted_count,
                        writing_assessed_count = EXCLUDED.writing_assessed_count,
                        speaking_completed_count = EXCLUDED.speaking_completed_count,
                        ai_review_completed_count = EXCLUDED.ai_review_completed_count,
                        updated_at = EXCLUDED.updated_at
                """),
                dict(r) | {"updated_at": now},
            )
            report.activity_rows_written += 1

        for reg in regs:
            dedup = f"user_registered:{reg['learner_id']}"
            ev_id = uuid5(NAMESPACE_URL, f"alua://analytics/{dedup}")
            res = session.execute(
                text("""
                    INSERT INTO analytics_events (
                        event_id, event_name, event_version, learner_id,
                        source, occurred_at, received_at, properties, deduplication_key
                    ) VALUES (
                        :event_id, 'user_registered', 1, :learner_id,
                        'server', :occurred_at, :received_at, '{"backfill": true}'::jsonb, :dedup
                    )
                    ON CONFLICT DO NOTHING
                """),
                {
                    "event_id": ev_id,
                    "learner_id": reg["learner_id"],
                    "occurred_at": reg["created_at"],
                    "received_at": now,
                    "dedup": dedup,
                },
            )
            report.registration_events_written += int(res.rowcount or 0)

    return report


def _main() -> None:
    parser = argparse.ArgumentParser(description="Backfill historical Alua analytics safely.")
    parser.add_argument("--apply", action="store_true", help="Write changes (default is dry-run).")
    parser.add_argument("--from", dest="date_from", type=date.fromisoformat, default=None)
    parser.add_argument("--to", dest="date_to", type=date.fromisoformat, default=None)
    args = parser.parse_args()
    report = run_backfill(
        get_database(),
        dry_run=not args.apply,
        date_from=args.date_from,
        date_to=args.date_to,
    )
    print(asdict(report))


if __name__ == "__main__":
    _main()
