"""Product analytics foundation: analytics_events, user_attribution, user_activity_daily."""

from alembic import op

revision = "20261227_0018"
down_revision = "20261222_0017"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE IF NOT EXISTS analytics_events (
            id BIGSERIAL PRIMARY KEY,
            event_id UUID NOT NULL,
            event_name VARCHAR(64) NOT NULL,
            event_version SMALLINT NOT NULL DEFAULT 1,
            learner_id VARCHAR(100) NULL REFERENCES learner_profiles(learner_id) ON DELETE SET NULL,
            anonymous_session_id VARCHAR(64) NULL,
            session_id VARCHAR(64) NULL,
            module VARCHAR(32) NULL,
            source VARCHAR(16) NOT NULL,
            occurred_at TIMESTAMPTZ NOT NULL,
            received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            properties JSONB NOT NULL DEFAULT '{}'::jsonb,
            deduplication_key VARCHAR(160) NULL,
            CONSTRAINT uq_analytics_events_event_id UNIQUE (event_id),
            CONSTRAINT ck_analytics_events_source CHECK (source IN ('server', 'web')),
            CONSTRAINT ck_analytics_events_version CHECK (event_version >= 1),
            CONSTRAINT ck_analytics_events_props_object CHECK (jsonb_typeof(properties) = 'object'),
            CONSTRAINT ck_analytics_events_props_size CHECK (pg_column_size(properties) <= 4096)
        )
    """)
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_analytics_events_dedup "
        "ON analytics_events (deduplication_key) WHERE deduplication_key IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_analytics_events_name_time "
        "ON analytics_events (event_name, occurred_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_analytics_events_learner_time "
        "ON analytics_events (learner_id, occurred_at) WHERE learner_id IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_analytics_events_occurred_at "
        "ON analytics_events (occurred_at)"
    )

    op.execute("""
        CREATE TABLE IF NOT EXISTS user_attribution (
            learner_id VARCHAR(100) PRIMARY KEY REFERENCES learner_profiles(learner_id) ON DELETE CASCADE,
            first_touch_at TIMESTAMPTZ NOT NULL,
            first_touch_source VARCHAR(64) NOT NULL,
            first_touch_medium VARCHAR(64) NULL,
            first_touch_campaign VARCHAR(128) NULL,
            first_touch_content VARCHAR(128) NULL,
            last_touch_at TIMESTAMPTZ NOT NULL,
            last_touch_source VARCHAR(64) NOT NULL,
            last_touch_medium VARCHAR(64) NULL,
            last_touch_campaign VARCHAR(128) NULL,
            last_touch_content VARCHAR(128) NULL,
            referrer_domain VARCHAR(128) NULL,
            landing_path VARCHAR(200) NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_user_attribution_first_source "
        "ON user_attribution (first_touch_source, first_touch_at)"
    )

    op.execute("""
        CREATE TABLE IF NOT EXISTS user_activity_daily (
            learner_id VARCHAR(100) NOT NULL REFERENCES learner_profiles(learner_id) ON DELETE CASCADE,
            activity_date DATE NOT NULL,
            first_activity_at TIMESTAMPTZ NOT NULL,
            last_activity_at TIMESTAMPTZ NOT NULL,
            reading_started_count INTEGER NOT NULL DEFAULT 0,
            reading_completed_count INTEGER NOT NULL DEFAULT 0,
            listening_started_count INTEGER NOT NULL DEFAULT 0,
            listening_completed_count INTEGER NOT NULL DEFAULT 0,
            writing_submitted_count INTEGER NOT NULL DEFAULT 0,
            writing_assessed_count INTEGER NOT NULL DEFAULT 0,
            speaking_completed_count INTEGER NOT NULL DEFAULT 0,
            ai_review_completed_count INTEGER NOT NULL DEFAULT 0,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (learner_id, activity_date)
        )
    """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_user_activity_daily_date "
        "ON user_activity_daily (activity_date)"
    )


def downgrade():
    op.execute("DROP TABLE IF EXISTS user_activity_daily")
    op.execute("DROP TABLE IF EXISTS user_attribution")
    op.execute("DROP TABLE IF EXISTS analytics_events")
