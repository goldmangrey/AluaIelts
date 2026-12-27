"""Internal read-only metric definitions (Asia/Almaty) for future Admin API (Stage 6B.3).

No public endpoints expose these functions in Stage 6B.1.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import text

from app.core.config import get_settings
from app.db.database import Database


def _tz() -> str:
    return get_settings().analytics_timezone or "Asia/Almaty"


def compute_active_users(db: Database, as_of_date: date) -> dict[str, int]:
    """Return DAU / WAU / MAU from real learning activity in user_activity_daily.

    Never sums DAU to compute MAU — counts distinct learner_id over each window.
    """
    with db.session() as session:
        row = session.execute(
            text("""
                SELECT
                    COUNT(DISTINCT learner_id) FILTER (WHERE activity_date = :d) AS dau,
                    COUNT(DISTINCT learner_id) FILTER (WHERE activity_date BETWEEN :w_start AND :d) AS wau,
                    COUNT(DISTINCT learner_id) FILTER (WHERE activity_date BETWEEN :m_start AND :d) AS mau
                FROM user_activity_daily
                WHERE activity_date BETWEEN :m_start AND :d
                  AND (
                    reading_completed_count > 0
                    OR listening_completed_count > 0
                    OR writing_submitted_count > 0
                    OR speaking_completed_count > 0
                    OR ai_review_completed_count > 0
                  )
            """),
            {
                "d": as_of_date,
                "w_start": as_of_date - timedelta(days=6),
                "m_start": as_of_date - timedelta(days=29),
            },
        ).mappings().one()
    return {
        "dau": int(row["dau"] or 0),
        "wau": int(row["wau"] or 0),
        "mau": int(row["mau"] or 0),
    }


def compute_retention(db: Database, as_of_date: date) -> dict[str, dict[str, Any]]:
    """Compute classic D1/D7/D14/D30 retention using learner_id.

    Only cohorts whose full observation window has elapsed are included.
    If eligible == 0, rate is None (never misrepresented as 0%).
    """
    tz = _tz()
    with db.session() as session:
        row = session.execute(
            text("""
                WITH users AS (
                    SELECT learner_id, (created_at AT TIME ZONE :tz)::date AS reg_date
                    FROM firebase_identities
                ),
                active AS (
                    SELECT DISTINCT learner_id, activity_date
                    FROM user_activity_daily
                    WHERE (
                        reading_completed_count > 0
                        OR listening_completed_count > 0
                        OR writing_submitted_count > 0
                        OR speaking_completed_count > 0
                        OR ai_review_completed_count > 0
                    )
                )
                SELECT
                    COUNT(*) FILTER (WHERE u.reg_date <= :d - 1) AS d1_elig,
                    COUNT(*) FILTER (WHERE u.reg_date <= :d - 1 AND EXISTS (
                        SELECT 1 FROM active a WHERE a.learner_id = u.learner_id AND a.activity_date = u.reg_date + 1
                    )) AS d1_ret,
                    COUNT(*) FILTER (WHERE u.reg_date <= :d - 7) AS d7_elig,
                    COUNT(*) FILTER (WHERE u.reg_date <= :d - 7 AND EXISTS (
                        SELECT 1 FROM active a WHERE a.learner_id = u.learner_id AND a.activity_date = u.reg_date + 7
                    )) AS d7_ret,
                    COUNT(*) FILTER (WHERE u.reg_date <= :d - 14) AS d14_elig,
                    COUNT(*) FILTER (WHERE u.reg_date <= :d - 14 AND EXISTS (
                        SELECT 1 FROM active a WHERE a.learner_id = u.learner_id AND a.activity_date = u.reg_date + 14
                    )) AS d14_ret,
                    COUNT(*) FILTER (WHERE u.reg_date <= :d - 30) AS d30_elig,
                    COUNT(*) FILTER (WHERE u.reg_date <= :d - 30 AND EXISTS (
                        SELECT 1 FROM active a WHERE a.learner_id = u.learner_id AND a.activity_date = u.reg_date + 30
                    )) AS d30_ret
                FROM users u
            """),
            {"tz": tz, "d": as_of_date},
        ).mappings().one()

    def _bucket(elig_key: str, ret_key: str) -> dict[str, Any]:
        eligible = int(row[elig_key] or 0)
        retained = int(row[ret_key] or 0)
        rate = round(retained / eligible * 100.0, 2) if eligible > 0 else None
        return {"eligible": eligible, "retained": retained, "rate_pct": rate}

    return {
        "d1": _bucket("d1_elig", "d1_ret"),
        "d7": _bucket("d7_elig", "d7_ret"),
        "d14": _bucket("d14_elig", "d14_ret"),
        "d30": _bucket("d30_elig", "d30_ret"),
    }


def compute_acquisition_breakdown(
    db: Database, date_from: date, date_to: date
) -> list[dict[str, Any]]:
    """Aggregate registrations by first_touch_source ('unknown' when absent)."""
    tz = _tz()
    with db.session() as session:
        rows = session.execute(
            text("""
                SELECT
                    COALESCE(ua.first_touch_source, 'unknown') AS source,
                    COUNT(*) AS registrations
                FROM firebase_identities fi
                LEFT JOIN user_attribution ua ON ua.learner_id = fi.learner_id
                WHERE (fi.created_at AT TIME ZONE :tz)::date BETWEEN :d_from AND :d_to
                GROUP BY 1
                ORDER BY 2 DESC, 1 ASC
            """),
            {"tz": tz, "d_from": date_from, "d_to": date_to},
        ).mappings().all()
    return [
        {"source": str(r["source"]), "registrations": int(r["registrations"])}
        for r in rows
    ]
