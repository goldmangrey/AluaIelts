"""Aggregate-only Firebase snapshot ORM model (Stage R3.1; no raw UIDs/PII)."""

from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base


class FirebaseMetricsSnapshotRow(Base):
    __tablename__ = "firebase_metrics_snapshots"
    __table_args__ = (
        CheckConstraint("jsonb_typeof(providers) = 'object'", name="ck_fb_snap_providers_obj"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True)
    total_firebase_users: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled_users: Mapped[int] = mapped_column(Integer, nullable=False)
    disabled_users: Mapped[int] = mapped_column(Integer, nullable=False)
    email_verified_users: Mapped[int] = mapped_column(Integer, nullable=False)
    matched_backend_users: Mapped[int] = mapped_column(Integer, nullable=False)
    firebase_only_users: Mapped[int] = mapped_column(Integer, nullable=False)
    providers: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
