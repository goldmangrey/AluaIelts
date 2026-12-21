"""Isolated shared AI review foundation; no personal data changes or backfill."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261117_0012"
down_revision = "20261115_0011"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "shared_ai_reviews",
        sa.Column("cache_key", sa.String(64), primary_key=True),
        sa.Column("key_document", postgresql.JSONB(), nullable=False),
        sa.Column("module", sa.String(16), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("exam_identity", sa.String(128), nullable=False),
        sa.Column("question_identity", sa.String(128), nullable=False),
        sa.Column("source_digest", sa.String(64), nullable=False),
        sa.Column("prompt_version", sa.String(128), nullable=False),
        sa.Column("validation_version", sa.String(128), nullable=False),
        sa.Column("response_schema_version", sa.String(128), nullable=False),
        sa.Column("model_policy_version", sa.String(128), nullable=False),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("raw_review", postgresql.JSONB(), nullable=False),
        sa.Column("evidence_provenance", postgresql.JSONB(), nullable=False),
        sa.Column("generation_metadata", postgresql.JSONB(), nullable=False),
        sa.Column("quality_status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("invalidated_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("cache_key ~ '^[0-9a-f]{64}$'", name="ck_shared_review_key"),
        sa.CheckConstraint("module IN ('reading','listening')", name="ck_shared_review_module"),
        sa.CheckConstraint(
            "category IN ('CORRECT','INCORRECT','UNANSWERED')", name="ck_shared_review_category"
        ),
        sa.CheckConstraint("source_digest ~ '^[0-9a-f]{64}$'", name="ck_shared_review_source"),
        sa.CheckConstraint(
            "quality_status = 'synthetic_validated'", name="ck_shared_review_quality"
        ),
        sa.CheckConstraint(
            "jsonb_typeof(key_document) = 'object' AND jsonb_typeof(raw_review) = 'object'"
            " AND jsonb_typeof(evidence_provenance) = 'object'"
            " AND jsonb_typeof(generation_metadata) = 'object'",
            name="ck_shared_review_objects",
        ),
        sa.CheckConstraint(
            "validated_at >= created_at AND"
            " (invalidated_at IS NULL OR invalidated_at >= validated_at)",
            name="ck_shared_review_times",
        ),
        sa.CheckConstraint(
            "length(exam_identity) > 0 AND length(question_identity) > 0 AND"
            " length(prompt_version) > 0 AND length(validation_version) > 0 AND"
            " length(response_schema_version) > 0 AND length(model_policy_version) > 0 AND"
            " length(language) > 0",
            name="ck_shared_review_identity",
        ),
    )
    op.create_index(
        "ix_shared_review_source",
        "shared_ai_reviews",
        ["module", "question_identity", "source_digest"],
    )
    op.create_table(
        "shared_ai_review_jobs",
        sa.Column("cache_key", sa.String(64), primary_key=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("fence", sa.BigInteger(), nullable=False),
        sa.Column("lease_token", sa.Uuid()),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("overall_deadline_at", sa.DateTime(timezone=True)),
        sa.Column("attempt_count", sa.BigInteger(), nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True)),
        sa.Column("last_error_code", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("cache_key ~ '^[0-9a-f]{64}$'", name="ck_shared_job_key"),
        sa.CheckConstraint(
            "status IN ('running','completed','retryable_failed','exhausted')",
            name="ck_shared_job_status",
        ),
        sa.CheckConstraint(
            "fence >= 1 AND attempt_count >= 1 AND fence >= attempt_count",
            name="ck_shared_job_counters",
        ),
        sa.CheckConstraint(
            "(status = 'running' AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL"
            " AND overall_deadline_at IS NOT NULL AND lease_expires_at <= overall_deadline_at"
            " AND lease_expires_at > updated_at AND next_retry_at IS NULL"
            " AND last_error_code IS NULL) OR"
            " (status <> 'running' AND lease_token IS NULL AND lease_expires_at IS NULL"
            " AND overall_deadline_at IS NULL)",
            name="ck_shared_job_lease",
        ),
        sa.CheckConstraint(
            "(status = 'retryable_failed' AND next_retry_at IS NOT NULL"
            " AND next_retry_at >= updated_at AND last_error_code IS NOT NULL) OR"
            " (status = 'exhausted' AND next_retry_at IS NULL AND last_error_code IS NOT NULL) OR"
            " (status IN ('running','completed') AND next_retry_at IS NULL"
            " AND last_error_code IS NULL)",
            name="ck_shared_job_retry",
        ),
        sa.CheckConstraint(
            "last_error_code IS NULL OR last_error_code ~ '^[a-z][a-z0-9_]{0,63}$'",
            name="ck_shared_job_error",
        ),
        sa.CheckConstraint("updated_at >= created_at", name="ck_shared_job_times"),
    )
    op.create_index(
        "ix_shared_job_expiry",
        "shared_ai_review_jobs",
        ["lease_expires_at"],
        postgresql_where=sa.text("status = 'running'"),
    )
    op.create_index(
        "ix_shared_job_retry",
        "shared_ai_review_jobs",
        ["next_retry_at"],
        postgresql_where=sa.text("status = 'retryable_failed'"),
    )


def downgrade():
    # Only these new tables; no historical personal tables are touched.
    op.drop_table("shared_ai_review_jobs")
    op.drop_table("shared_ai_reviews")
