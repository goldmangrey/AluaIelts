"""R3.1 additive migration: aggregate-only firebase_metrics_snapshots (no raw UIDs/PII)."""

from alembic import op

revision = "20261228_0020"
down_revision = "20261228_0019"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE IF NOT EXISTS firebase_metrics_snapshots (
            id BIGSERIAL PRIMARY KEY,
            snapshot_date DATE NOT NULL UNIQUE,
            total_firebase_users INTEGER NOT NULL,
            enabled_users INTEGER NOT NULL,
            disabled_users INTEGER NOT NULL,
            email_verified_users INTEGER NOT NULL,
            matched_backend_users INTEGER NOT NULL,
            firebase_only_users INTEGER NOT NULL,
            providers JSONB NOT NULL DEFAULT '{}'::jsonb,
            captured_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_fb_snap_counts_nonneg CHECK (
                total_firebase_users >= 0 AND enabled_users >= 0 AND disabled_users >= 0
                AND email_verified_users >= 0 AND matched_backend_users >= 0
                AND firebase_only_users >= 0
            ),
            CONSTRAINT ck_fb_snap_providers_obj CHECK (jsonb_typeof(providers) = 'object')
        )
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS firebase_metrics_snapshots")
