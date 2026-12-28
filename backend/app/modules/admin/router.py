"""Read-only Admin Backend API endpoints (Stage R3.1).

Strictly protected by require_admin_owner + Cache-Control: private, no-store.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from app.core.config import get_settings
from app.db.database import get_database
from app.modules.admin.auth import AdminIdentity, admin_no_store, require_admin_owner
from app.modules.admin.common import PeriodName, meta_block, resolve_window, safe_delta
from app.modules.analytics.aggregation import compute_active_users, compute_retention
from app.modules.finops.aggregation import compute_ai_overview, compute_provider_breakdown

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin_owner), Depends(admin_no_store)],
)
Admin = Annotated[AdminIdentity, Depends(require_admin_owner)]


def _window(
    period: PeriodName = Query("30d"),
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
):
    return resolve_window(period=period, date_from=date_from, date_to=date_to)


@router.get("/overview")
def overview(admin: Admin, window=Depends(_window)):
    db = get_database()
    tz = window.timezone
    active = compute_active_users(db, window.date_to)
    retention = compute_retention(db, window.date_to)
    ai_now = compute_ai_overview(db, window.since_utc, window.until_utc)

    with db.session() as s:
        counts = s.execute(
            text("""
                SELECT
                    (SELECT count(*) FROM firebase_identities) AS backend_registered_users,
                    (SELECT count(*) FROM firebase_identities
                        WHERE (created_at AT TIME ZONE :tz)::date BETWEEN :df AND :dt) AS new_regs,
                    (SELECT count(*) FROM firebase_identities
                        WHERE (created_at AT TIME ZONE :tz)::date BETWEEN :pf AND :pt) AS prev_regs,
                    (SELECT count(DISTINCT uad.learner_id) FROM user_activity_daily uad
                        INNER JOIN firebase_identities fi ON fi.learner_id = uad.learner_id
                        WHERE uad.reading_completed_count > 0 OR uad.listening_completed_count > 0
                           OR uad.writing_submitted_count > 0 OR uad.speaking_completed_count > 0
                           OR uad.ai_review_completed_count > 0) AS activated_learners,
                    (SELECT count(DISTINCT uad.learner_id) FROM user_activity_daily uad
                        INNER JOIN firebase_identities fi ON fi.learner_id = uad.learner_id
                        WHERE uad.reading_completed_count > 0 OR uad.listening_completed_count > 0) AS first_completed_test_learners,
                    (SELECT COALESCE(sum(reading_completed_count + listening_completed_count), 0)
                        FROM user_activity_daily WHERE activity_date BETWEEN :df AND :dt) AS completed_tests,
                    (SELECT COALESCE(sum(ai_review_completed_count), 0)
                        FROM user_activity_daily WHERE activity_date BETWEEN :df AND :dt) AS ai_reviews,
                    (SELECT COALESCE(sum(writing_assessed_count), 0)
                        FROM user_activity_daily WHERE activity_date BETWEEN :df AND :dt) AS writing_evaluations,
                    (SELECT COALESCE(sum(reading_completed_count + listening_completed_count), 0)
                        FROM user_activity_daily WHERE activity_date BETWEEN :pf AND :pt) AS prev_completed_tests,
                    (SELECT COALESCE(sum(ai_review_completed_count), 0)
                        FROM user_activity_daily WHERE activity_date BETWEEN :pf AND :pt) AS prev_ai_reviews,
                    (SELECT COALESCE(sum(writing_assessed_count), 0)
                        FROM user_activity_daily WHERE activity_date BETWEEN :pf AND :pt) AS prev_writing_evaluations
            """),
            {
                "tz": tz,
                "df": window.date_from,
                "dt": window.date_to,
                "pf": window.prev_from,
                "pt": window.prev_to,
            },
        ).mappings().one()
        series_rows = s.execute(
            text("""
                WITH days AS (
                    SELECT generate_series(CAST(:df AS date), CAST(:dt AS date), interval '1 day')::date AS day
                ),
                regs AS (
                    SELECT (created_at AT TIME ZONE :tz)::date AS day, COUNT(*)::int AS registrations
                    FROM firebase_identities
                    WHERE (created_at AT TIME ZONE :tz)::date BETWEEN :df AND :dt
                    GROUP BY 1
                ),
                act AS (
                    SELECT
                        activity_date AS day,
                        COUNT(DISTINCT learner_id)::int AS active_learners,
                        COALESCE(SUM(reading_completed_count + listening_completed_count), 0)::int AS completed_tests,
                        COALESCE(SUM(ai_review_completed_count), 0)::int AS ai_reviews,
                        COALESCE(SUM(writing_assessed_count), 0)::int AS writing_evaluations
                    FROM user_activity_daily
                    WHERE activity_date BETWEEN :df AND :dt
                    GROUP BY 1
                )
                SELECT
                    d.day,
                    COALESCE(r.registrations, 0)::int AS registrations,
                    COALESCE(a.active_learners, 0)::int AS active_learners,
                    COALESCE(a.completed_tests, 0)::int AS completed_tests,
                    COALESCE(a.ai_reviews, 0)::int AS ai_reviews,
                    COALESCE(a.writing_evaluations, 0)::int AS writing_evaluations
                FROM days d
                LEFT JOIN regs r ON r.day = d.day
                LEFT JOIN act a ON a.day = d.day
                ORDER BY d.day ASC
            """),
            {"tz": tz, "df": window.date_from, "dt": window.date_to},
        ).mappings().all()
        snap = s.execute(
            text("""
                SELECT snapshot_date, total_firebase_users, matched_backend_users,
                       firebase_only_users, captured_at
                FROM firebase_metrics_snapshots
                ORDER BY snapshot_date DESC LIMIT 1
            """)
        ).mappings().first()

    return {
        "meta": meta_block(window),
        "firebase_snapshot": dict(snap) if snap else None,
        "kpis": {
            "backend_registered_users": int(counts["backend_registered_users"] or 0),
            "new_registrations": int(counts["new_regs"] or 0),
            "new_registrations_delta": safe_delta(int(counts["new_regs"] or 0), int(counts["prev_regs"] or 0)),
            "activated_learners": int(counts["activated_learners"] or 0),
            "activation_rate_pct": (
                round((int(counts["activated_learners"] or 0) / int(counts["backend_registered_users"])) * 100.0, 2)
                if int(counts["backend_registered_users"] or 0) > 0
                else None
            ),
            "first_completed_test_learners": int(counts["first_completed_test_learners"] or 0),
            "first_completed_test_rate_pct": (
                round((int(counts["first_completed_test_learners"] or 0) / int(counts["backend_registered_users"])) * 100.0, 2)
                if int(counts["backend_registered_users"] or 0) > 0
                else None
            ),
            "dau": active["dau"],
            "wau": active["wau"],
            "mau": active["mau"],
            "retention_d1_pct": retention["d1"]["rate_pct"],
            "retention_d7_pct": retention["d7"]["rate_pct"],
            "retention_d30_pct": retention["d30"]["rate_pct"],
            "completed_tests": int(counts["completed_tests"] or 0),
            "completed_tests_delta": safe_delta(int(counts["completed_tests"] or 0), int(counts["prev_completed_tests"] or 0)),
            "ai_reviews": int(counts["ai_reviews"] or 0),
            "ai_reviews_delta": safe_delta(int(counts["ai_reviews"] or 0), int(counts["prev_ai_reviews"] or 0)),
            "writing_evaluations": int(counts["writing_evaluations"] or 0),
            "writing_evaluations_delta": safe_delta(int(counts["writing_evaluations"] or 0), int(counts["prev_writing_evaluations"] or 0)),
            "ai_logical_requests": ai_now["logical_requests"],
            "ai_input_tokens": ai_now["input_tokens"],
            "ai_output_tokens": ai_now["output_tokens"],
            "estimated_ai_cost_usd": ai_now["estimated_cost_usd"],
            "actual_ai_cost_usd": ai_now["actual_cost_usd"],
            "cache_hit_rate": ai_now["overall_cache_hit_rate"],
        },
        "timeseries": [
            {
                "date": r["day"].isoformat(),
                "registrations": int(r["registrations"]),
                "active_learners": int(r["active_learners"]),
                "completed_tests": int(r["completed_tests"]),
                "ai_reviews": int(r["ai_reviews"]),
                "writing_evaluations": int(r["writing_evaluations"]),
            }
            for r in series_rows
        ],
    }


@router.get("/users")
def users(
    admin: Admin,
    page: int = Query(1, ge=1, le=10000),
    page_size: int = Query(25, ge=1, le=100),
    window=Depends(_window),
):
    offset = (page - 1) * page_size
    db = get_database()
    with db.session() as s:
        total = int(s.scalar(text("SELECT count(*) FROM firebase_identities")) or 0)
        rows = s.execute(
            text("""
                SELECT
                    fi.learner_id,
                    fi.created_at AS registered_at,
                    MAX(uad.last_activity_at) AS last_activity_at,
                    COALESCE(SUM(uad.reading_completed_count + uad.listening_completed_count), 0)::int AS completed_tests,
                    COALESCE(SUM(uad.ai_review_completed_count), 0)::int AS ai_reviews_count,
                    COALESCE(SUM(uad.writing_submitted_count), 0)::int AS writing_count,
                    COALESCE(ua.first_touch_source, 'unknown') AS acquisition_source
                FROM firebase_identities fi
                LEFT JOIN user_activity_daily uad ON uad.learner_id = fi.learner_id
                LEFT JOIN user_attribution ua ON ua.learner_id = fi.learner_id
                GROUP BY fi.learner_id, fi.created_at, ua.first_touch_source
                ORDER BY fi.created_at DESC
                LIMIT :limit OFFSET :offset
            """),
            {"limit": page_size, "offset": offset},
        ).mappings().all()
    return {
        "meta": meta_block(window),
        "items": [dict(r) for r in rows],
        "pagination": {"page": page, "page_size": page_size, "total": total},
    }


@router.get("/acquisition")
def acquisition(
    admin: Admin,
    touch: Literal["first", "last"] = Query("first"),
    window=Depends(_window),
):
    src_col = "first_touch_source" if touch == "first" else "last_touch_source"
    med_col = "first_touch_medium" if touch == "first" else "last_touch_medium"
    camp_col = "first_touch_campaign" if touch == "first" else "last_touch_campaign"
    db = get_database()
    with db.session() as s:
        rows = s.execute(
            text(f"""
                SELECT
                    COALESCE(ua.{src_col}, 'unknown') AS source,
                    ua.{med_col} AS medium,
                    ua.{camp_col} AS campaign,
                    COUNT(*)::int AS registrations
                FROM firebase_identities fi
                LEFT JOIN user_attribution ua ON ua.learner_id = fi.learner_id
                WHERE (fi.created_at AT TIME ZONE :tz)::date BETWEEN :df AND :dt
                GROUP BY 1, 2, 3
                ORDER BY 4 DESC, 1 ASC
            """),
            {"tz": window.timezone, "df": window.date_from, "dt": window.date_to},
        ).mappings().all()
    total = sum(int(r["registrations"]) for r in rows)
    attributed = sum(int(r["registrations"]) for r in rows if r["source"] not in {"unknown", "direct"})
    return {
        "meta": meta_block(window),
        "touch": touch,
        "total_registrations": total,
        "attributed_registrations": attributed,
        "attribution_coverage_pct": round((attributed / total) * 100.0, 2) if total > 0 else None,
        "items": [
            {
                "source": r["source"],
                "medium": r["medium"],
                "campaign": r["campaign"],
                "source_medium": f"{r['source']} / {r['medium']}" if r["medium"] else r["source"],
                "registrations": int(r["registrations"]),
            }
            for r in rows
        ],
    }


@router.get("/retention")
def retention(admin: Admin, window=Depends(_window)):
    db = get_database()
    summary = compute_retention(db, window.date_to)
    with db.session() as s:
        cohort_rows = s.execute(
            text("""
                WITH cohorts AS (
                    SELECT
                        fi.learner_id,
                        date_trunc('week', (fi.created_at AT TIME ZONE :tz)::date)::date AS cohort_week,
                        (fi.created_at AT TIME ZONE :tz)::date AS reg_date
                    FROM firebase_identities fi
                    WHERE (fi.created_at AT TIME ZONE :tz)::date <= :dt
                )
                SELECT
                    c.cohort_week,
                    COUNT(DISTINCT c.learner_id)::int AS size,
                    COUNT(DISTINCT c.learner_id) FILTER (
                        WHERE c.reg_date + 1 <= :dt
                          AND EXISTS (
                              SELECT 1 FROM user_activity_daily u
                              WHERE u.learner_id = c.learner_id
                                AND u.activity_date = c.reg_date + 1
                          )
                    )::int AS d1_retained,
                    COUNT(DISTINCT c.learner_id) FILTER (WHERE c.reg_date + 1 <= :dt)::int AS d1_eligible,
                    COUNT(DISTINCT c.learner_id) FILTER (
                        WHERE c.reg_date + 7 <= :dt
                          AND EXISTS (
                              SELECT 1 FROM user_activity_daily u
                              WHERE u.learner_id = c.learner_id
                                AND u.activity_date = c.reg_date + 7
                          )
                    )::int AS d7_retained,
                    COUNT(DISTINCT c.learner_id) FILTER (WHERE c.reg_date + 7 <= :dt)::int AS d7_eligible,
                    COUNT(DISTINCT c.learner_id) FILTER (
                        WHERE c.reg_date + 14 <= :dt
                          AND EXISTS (
                              SELECT 1 FROM user_activity_daily u
                              WHERE u.learner_id = c.learner_id
                                AND u.activity_date = c.reg_date + 14
                          )
                    )::int AS d14_retained,
                    COUNT(DISTINCT c.learner_id) FILTER (WHERE c.reg_date + 14 <= :dt)::int AS d14_eligible,
                    COUNT(DISTINCT c.learner_id) FILTER (
                        WHERE c.reg_date + 30 <= :dt
                          AND EXISTS (
                              SELECT 1 FROM user_activity_daily u
                              WHERE u.learner_id = c.learner_id
                                AND u.activity_date = c.reg_date + 30
                          )
                    )::int AS d30_retained,
                    COUNT(DISTINCT c.learner_id) FILTER (WHERE c.reg_date + 30 <= :dt)::int AS d30_eligible
                FROM cohorts c
                GROUP BY c.cohort_week
                ORDER BY c.cohort_week DESC
                LIMIT 12
            """),
            {"tz": window.timezone, "dt": window.date_to},
        ).mappings().all()

    def _cell(retained: int, eligible: int) -> dict[str, int | float | None | bool]:
        if eligible <= 0:
            return {"retained": 0, "eligible": 0, "rate_pct": None, "mature": False}
        return {
            "retained": retained,
            "eligible": eligible,
            "rate_pct": round((retained / eligible) * 100.0, 2),
            "mature": True,
        }

    return {
        "meta": meta_block(window),
        "summary": summary,
        "cohorts": [
            {
                "cohort_week": r["cohort_week"].isoformat(),
                "size": int(r["size"]),
                "d1": _cell(int(r["d1_retained"]), int(r["d1_eligible"])),
                "d7": _cell(int(r["d7_retained"]), int(r["d7_eligible"])),
                "d14": _cell(int(r["d14_retained"]), int(r["d14_eligible"])),
                "d30": _cell(int(r["d30_retained"]), int(r["d30_eligible"])),
            }
            for r in cohort_rows
        ],
    }


@router.get("/learning")
def learning(admin: Admin, window=Depends(_window)):
    db = get_database()
    with db.session() as s:
        row = s.execute(
            text("""
                SELECT
                    COALESCE(SUM(reading_started_count), 0)::int AS reading_started,
                    COALESCE(SUM(reading_completed_count), 0)::int AS reading_completed,
                    COALESCE(SUM(listening_started_count), 0)::int AS listening_started,
                    COALESCE(SUM(listening_completed_count), 0)::int AS listening_completed,
                    COALESCE(SUM(writing_submitted_count), 0)::int AS writing_submitted,
                    COALESCE(SUM(writing_assessed_count), 0)::int AS writing_assessed,
                    COUNT(DISTINCT learner_id)::int AS unique_learners
                FROM user_activity_daily
                WHERE activity_date BETWEEN :df AND :dt
            """),
            {"df": window.date_from, "dt": window.date_to},
        ).mappings().one()
        moments = s.execute(
            text("""
                SELECT
                    COUNT(*) FILTER (WHERE event_name = 'listening_play_moment_used')::int AS play_moment,
                    COUNT(*) FILTER (WHERE event_name = 'listening_loop_moment_used')::int AS loop_moment,
                    COUNT(*) FILTER (WHERE event_name = 'writing_attempt_created')::int AS writing_created
                FROM analytics_events
                WHERE occurred_at >= :since AND occurred_at < :until
            """),
            {"since": window.since_utc, "until": window.until_utc},
        ).mappings().one()
        series_rows = s.execute(
            text("""
                WITH days AS (
                    SELECT generate_series(CAST(:df AS date), CAST(:dt AS date), interval '1 day')::date AS day
                ),
                act AS (
                    SELECT
                        activity_date AS day,
                        COALESCE(SUM(reading_completed_count), 0)::int AS reading_completed,
                        COALESCE(SUM(listening_completed_count), 0)::int AS listening_completed,
                        COALESCE(SUM(writing_submitted_count), 0)::int AS writing_submitted,
                        COUNT(DISTINCT learner_id)::int AS unique_learners
                    FROM user_activity_daily
                    WHERE activity_date BETWEEN :df AND :dt
                    GROUP BY 1
                )
                SELECT
                    d.day,
                    COALESCE(a.reading_completed, 0)::int AS reading_completed,
                    COALESCE(a.listening_completed, 0)::int AS listening_completed,
                    COALESCE(a.writing_submitted, 0)::int AS writing_submitted,
                    COALESCE(a.unique_learners, 0)::int AS unique_learners
                FROM days d
                LEFT JOIN act a ON a.day = d.day
                ORDER BY d.day ASC
            """),
            {"df": window.date_from, "dt": window.date_to},
        ).mappings().all()
    rs, rc = int(row["reading_started"]), int(row["reading_completed"])
    ls, lc = int(row["listening_started"]), int(row["listening_completed"])
    return {
        "meta": meta_block(window),
        "unique_learners": int(row["unique_learners"]),
        "reading": {"started": rs, "completed": rc, "completion_rate": round(rc / rs, 4) if rs else None},
        "listening": {
            "started": ls,
            "completed": lc,
            "completion_rate": round(lc / ls, 4) if ls else None,
            "play_moment_used": int(moments["play_moment"]),
            "loop_moment_used": int(moments["loop_moment"]),
        },
        "writing": {
            "created": int(moments["writing_created"]),
            "submitted": int(row["writing_submitted"]),
            "assessed": int(row["writing_assessed"]),
        },
        "timeseries": [
            {
                "date": r["day"].isoformat(),
                "reading_completed": int(r["reading_completed"]),
                "listening_completed": int(r["listening_completed"]),
                "writing_submitted": int(r["writing_submitted"]),
                "unique_learners": int(r["unique_learners"]),
            }
            for r in series_rows
        ],
    }


@router.get("/writing")
def writing(admin: Admin, window=Depends(_window)):
    db = get_database()
    with db.session() as s:
        row = s.execute(
            text("""
                SELECT
                    COUNT(*)::int AS attempts,
                    COUNT(*) FILTER (WHERE status = 'submitted' OR completed_at IS NOT NULL)::int AS submitted,
                    COUNT(*) FILTER (WHERE assessment IS NOT NULL)::int AS assessed,
                    COUNT(*) FILTER (WHERE ai_status = 'invalid_response')::int AS invalid_response,
                    COUNT(*) FILTER (WHERE ai_status = 'rate_limited')::int AS rate_limited,
                    COUNT(*) FILTER (WHERE ai_status = 'provider_unavailable')::int AS provider_unavailable,
                    COUNT(*) FILTER (WHERE ai_status = 'pending')::int AS pending,
                    AVG(ai_calls) FILTER (WHERE assessment IS NOT NULL) AS avg_calls_per_assessed
                FROM writing_attempts
                WHERE (created_at AT TIME ZONE :tz)::date BETWEEN :df AND :dt
            """),
            {"tz": window.timezone, "df": window.date_from, "dt": window.date_to},
        ).mappings().one()
    sub = int(row["submitted"])
    ass = int(row["assessed"])
    return {
        "meta": meta_block(window),
        "attempts": int(row["attempts"]),
        "submitted": sub,
        "assessed": ass,
        "invalid_response": int(row["invalid_response"]),
        "rate_limited": int(row["rate_limited"]),
        "provider_unavailable": int(row["provider_unavailable"]),
        "pending": int(row["pending"]),
        "success_rate": round(ass / sub, 4) if sub else None,
        "avg_calls_per_assessed": round(float(row["avg_calls_per_assessed"]), 2) if row["avg_calls_per_assessed"] is not None else None,
    }


@router.get("/ai/overview")
def ai_overview(admin: Admin, window=Depends(_window)):
    return {"meta": meta_block(window), **compute_ai_overview(get_database(), window.since_utc, window.until_utc)}


@router.get("/ai/providers")
def ai_providers(admin: Admin, window=Depends(_window)):
    return {"meta": meta_block(window), "items": compute_provider_breakdown(get_database(), window.since_utc, window.until_utc)}


@router.get("/ai/cache")
def ai_cache(admin: Admin, window=Depends(_window)):
    ov = compute_ai_overview(get_database(), window.since_utc, window.until_utc)
    return {
        "meta": meta_block(window),
        "personal_hits": ov["personal_cache_hits"],
        "shared_hits": ov["shared_cache_hits"],
        "single_flight_followers": ov["single_flight_followers"],
        "avoided_generations": ov["avoided_generations"],
        "personal_hit_rate": ov["personal_cache_hit_rate"],
        "shared_hit_rate": ov["shared_cache_hit_rate"],
        "overall_hit_rate": ov["overall_cache_hit_rate"],
        "estimated_savings_usd": ov["estimated_cost_savings_usd"],
        "canary_percent": get_settings().shared_ai_review_canary_percent,
    }


@router.get("/ai/costs")
def ai_costs(admin: Admin, window=Depends(_window)):
    db = get_database()
    ov = compute_ai_overview(db, window.since_utc, window.until_utc)
    providers = compute_provider_breakdown(db, window.since_utc, window.until_utc)
    with db.session() as s:
        by_module = s.execute(
            text("""
                SELECT module, SUM(estimated_cost_usd) AS estimated_cost_usd,
                       SUM(full_paid_cost_usd) AS full_paid_cost_usd,
                       COUNT(*) FILTER (WHERE status IN ('success','failure'))::int AS attempts
                FROM ai_usage_ledger
                WHERE occurred_at >= :since AND occurred_at < :until
                GROUP BY module ORDER BY module
            """),
            {"since": window.since_utc, "until": window.until_utc},
        ).mappings().all()
        ledger_meta = s.execute(
            text("SELECT MAX(occurred_at) AS latest_event_at, COUNT(*)::int AS total_events FROM ai_usage_ledger")
        ).mappings().one()
    return {
        "meta": meta_block(window),
        "latest_event_at": ledger_meta["latest_event_at"].isoformat() if ledger_meta["latest_event_at"] else None,
        "total_events": int(ledger_meta["total_events"] or 0),
        "actual_cost_usd": ov["actual_cost_usd"],
        "estimated_cost_usd": ov["estimated_cost_usd"],
        "full_paid_cost_usd": ov["full_paid_cost_usd"],
        "estimated_cost_kzt": ov["estimated_cost_kzt"],
        "cost_coverage_pct": ov["cost_coverage_pct"],
        "unknown_cost_attempts": ov["unknown_cost_attempts"],
        "by_provider": providers,
        "by_module": [
            {
                "module": r["module"],
                "attempts": int(r["attempts"]),
                "estimated_cost_usd": str(r["estimated_cost_usd"]) if r["estimated_cost_usd"] is not None else None,
                "full_paid_cost_usd": str(r["full_paid_cost_usd"]) if r["full_paid_cost_usd"] is not None else None,
            }
            for r in by_module
        ],
    }


@router.get("/speaking/interest")
def speaking_interest(admin: Admin, window=Depends(_window)):
    db = get_database()
    with db.session() as s:
        row = s.execute(
            text("""
                SELECT
                    COUNT(*) FILTER (WHERE event_name = 'speaking_page_viewed')::int AS page_views,
                    COUNT(DISTINCT COALESCE(learner_id, anonymous_session_id))
                        FILTER (WHERE event_name = 'speaking_page_viewed')::int AS unique_visitors,
                    COUNT(*) FILTER (WHERE event_name = 'speaking_interest_registered')::int AS interest_events
                FROM analytics_events
                WHERE occurred_at >= :since AND occurred_at < :until
            """),
            {"since": window.since_utc, "until": window.until_utc},
        ).mappings().one()
    return {
        "meta": meta_block(window),
        "page_views": int(row["page_views"]),
        "unique_visitors": int(row["unique_visitors"]),
        "interest_events": int(row["interest_events"]),
        "speaking_sessions_enabled": False,
    }
