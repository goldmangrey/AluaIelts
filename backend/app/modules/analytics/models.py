"""Product analytics ORM models (Stage 6B.1). No PII, essays, audio, or prompts."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base


class AnalyticsEventRow(Base):
    __tablename__ = "analytics_events"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_analytics_events_event_id"),
        CheckConstraint("source IN ('server', 'web')", name="ck_analytics_events_source"),
        CheckConstraint("event_version >= 1", name="ck_analytics_events_version"),
        CheckConstraint(
            "jsonb_typeof(properties) = 'object'", name="ck_analytics_events_props_object"
        ),
        CheckConstraint(
            "pg_column_size(properties) <= 4096", name="ck_analytics_events_props_size"
        ),
        Index(
            "uq_analytics_events_dedup",
            "deduplication_key",
            unique=True,
            postgresql_where=text("deduplication_key IS NOT NULL"),
        ),
        Index("ix_analytics_events_name_time", "event_name", "occurred_at"),
        Index(
            "ix_analytics_events_learner_time",
            "learner_id",
            "occurred_at",
            postgresql_where=text("learner_id IS NOT NULL"),
        ),
        Index("ix_analytics_events_occurred_at", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    event_name: Mapped[str] = mapped_column(String(64), nullable=False)
    event_version: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    learner_id: Mapped[str | None] = mapped_column(
        String(100), ForeignKey("learner_profiles.learner_id", ondelete="SET NULL"), nullable=True
    )
    anonymous_session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    module: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    properties: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    deduplication_key: Mapped[str | None] = mapped_column(String(160), nullable=True)


class UserAttributionRow(Base):
    __tablename__ = "user_attribution"
    __table_args__ = (
        Index("ix_user_attribution_first_source", "first_touch_source", "first_touch_at"),
    )

    learner_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("learner_profiles.learner_id", ondelete="CASCADE"),
        primary_key=True,
    )
    first_touch_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    first_touch_source: Mapped[str] = mapped_column(String(64), nullable=False)
    first_touch_medium: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_touch_campaign: Mapped[str | None] = mapped_column(String(128), nullable=True)
    first_touch_content: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_touch_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_touch_source: Mapped[str] = mapped_column(String(64), nullable=False)
    last_touch_medium: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_touch_campaign: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_touch_content: Mapped[str | None] = mapped_column(String(128), nullable=True)
    referrer_domain: Mapped[str | None] = mapped_column(String(128), nullable=True)
    landing_path: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserActivityDailyRow(Base):
    __tablename__ = "user_activity_daily"
    __table_args__ = (Index("ix_user_activity_daily_date", "activity_date"),)

    learner_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("learner_profiles.learner_id", ondelete="CASCADE"),
        primary_key=True,
    )
    activity_date: Mapped[date] = mapped_column(Date, primary_key=True)
    first_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reading_started_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reading_completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    listening_started_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    listening_completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    writing_submitted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    writing_assessed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    speaking_completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_review_completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
