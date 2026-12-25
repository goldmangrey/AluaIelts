"""Writing recovery and timestamped cost reservations; no historical counters reset."""

from alembic import op

revision = "20261222_0017"
down_revision = "20261207_0016"
branch_labels = None
depends_on = None


def upgrade():
    # 0008 constructs tables from current ORM metadata on a fresh installation.
    op.execute("ALTER TABLE writing_attempts ADD COLUMN IF NOT EXISTS ai_retry_at TIMESTAMPTZ")
    op.execute("""
        CREATE TABLE IF NOT EXISTS writing_assessment_runs (
            lease VARCHAR(36) PRIMARY KEY,
            attempt_id VARCHAR(36) NOT NULL REFERENCES writing_attempts(id),
            owner VARCHAR NOT NULL REFERENCES learner_profiles(learner_id),
            started_at TIMESTAMPTZ NOT NULL,
            calls INTEGER NOT NULL CONSTRAINT writing_run_calls_range CHECK (calls BETWEEN 0 AND 2)
        )
    """)
    for column in ("attempt_id", "owner", "started_at"):
        op.execute(
            f"CREATE INDEX IF NOT EXISTS ix_writing_assessment_runs_{column} "
            f"ON writing_assessment_runs ({column})"
        )


def downgrade():
    # Preserve financial accounting and learner history on application rollback.
    pass
