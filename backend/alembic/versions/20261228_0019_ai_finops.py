"""R2 AI FinOps foundation: ai_model_pricing, ai_usage_ledger, ai_budget_limits."""

from alembic import op

revision = "20261228_0019"
down_revision = "20261227_0018"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE IF NOT EXISTS ai_model_pricing (
            id BIGSERIAL PRIMARY KEY,
            provider VARCHAR(32) NOT NULL,
            model VARCHAR(128) NOT NULL,
            pricing_version VARCHAR(64) NOT NULL,
            currency VARCHAR(8) NOT NULL DEFAULT 'USD',
            input_per_1m_usd NUMERIC(14, 6) NULL,
            cached_input_per_1m_usd NUMERIC(14, 6) NULL,
            output_per_1m_usd NUMERIC(14, 6) NULL,
            audio_input_per_sec_usd NUMERIC(14, 6) NULL,
            audio_output_per_sec_usd NUMERIC(14, 6) NULL,
            billing_unit VARCHAR(32) NOT NULL DEFAULT 'token',
            is_free_tier BOOLEAN NOT NULL DEFAULT false,
            pricing_source VARCHAR(256) NULL,
            effective_from TIMESTAMPTZ NOT NULL,
            effective_to TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_ai_pricing_version UNIQUE (provider, model, pricing_version),
            CONSTRAINT ck_ai_pricing_dates CHECK (effective_to IS NULL OR effective_to > effective_from),
            CONSTRAINT ck_ai_pricing_nonneg CHECK (
                (input_per_1m_usd IS NULL OR input_per_1m_usd >= 0) AND
                (cached_input_per_1m_usd IS NULL OR cached_input_per_1m_usd >= 0) AND
                (output_per_1m_usd IS NULL OR output_per_1m_usd >= 0) AND
                (audio_input_per_sec_usd IS NULL OR audio_input_per_sec_usd >= 0) AND
                (audio_output_per_sec_usd IS NULL OR audio_output_per_sec_usd >= 0)
            )
        )
    """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ai_pricing_lookup "
        "ON ai_model_pricing (provider, model, effective_from DESC)"
    )

    op.execute("""
        CREATE TABLE IF NOT EXISTS ai_usage_ledger (
            id BIGSERIAL PRIMARY KEY,
            event_id UUID NOT NULL,
            logical_request_id VARCHAR(128) NOT NULL,
            provider_attempt_id VARCHAR(160) NOT NULL,
            learner_id VARCHAR(100) NULL REFERENCES learner_profiles(learner_id) ON DELETE SET NULL,
            ticket_id UUID NULL,
            module VARCHAR(32) NOT NULL,
            task_type VARCHAR(64) NOT NULL,
            provider VARCHAR(32) NULL,
            model VARCHAR(128) NULL,
            attempt_number INTEGER NOT NULL DEFAULT 1,
            input_tokens INTEGER NULL,
            cached_input_tokens INTEGER NULL,
            output_tokens INTEGER NULL,
            reasoning_tokens INTEGER NULL,
            total_tokens INTEGER NULL,
            audio_input_seconds NUMERIC(10, 3) NULL,
            audio_output_seconds NUMERIC(10, 3) NULL,
            latency_ms INTEGER NULL,
            status VARCHAR(24) NOT NULL,
            error_code VARCHAR(64) NULL,
            cache_status VARCHAR(32) NOT NULL DEFAULT 'miss',
            is_retry BOOLEAN NOT NULL DEFAULT false,
            is_fallback BOOLEAN NOT NULL DEFAULT false,
            usage_source VARCHAR(24) NOT NULL DEFAULT 'unavailable',
            pricing_version VARCHAR(64) NULL,
            actual_cost_usd NUMERIC(14, 8) NULL,
            estimated_cost_usd NUMERIC(14, 8) NULL,
            full_paid_cost_usd NUMERIC(14, 8) NULL,
            occurred_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_ai_ledger_event_id UNIQUE (event_id),
            CONSTRAINT uq_ai_ledger_attempt_id UNIQUE (provider_attempt_id),
            CONSTRAINT ck_ai_ledger_attempt_num CHECK (attempt_number >= 0),
            CONSTRAINT ck_ai_ledger_status CHECK (status IN ('success', 'failure', 'cache_hit', 'skipped')),
            CONSTRAINT ck_ai_ledger_usage_source CHECK (usage_source IN ('provider_reported', 'locally_estimated', 'unavailable')),
            CONSTRAINT ck_ai_ledger_cache_status CHECK (cache_status IN ('miss', 'personal_hit', 'shared_hit', 'single_flight_follower', 'ineligible')),
            CONSTRAINT ck_ai_ledger_costs_nonneg CHECK (
                (actual_cost_usd IS NULL OR actual_cost_usd >= 0) AND
                (estimated_cost_usd IS NULL OR estimated_cost_usd >= 0) AND
                (full_paid_cost_usd IS NULL OR full_paid_cost_usd >= 0)
            )
        )
    """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ai_ledger_occurred_at ON ai_usage_ledger (occurred_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ai_ledger_logical_req ON ai_usage_ledger (logical_request_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ai_ledger_provider_time ON ai_usage_ledger (provider, occurred_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ai_ledger_module_time ON ai_usage_ledger (module, occurred_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ai_ledger_learner_time "
        "ON ai_usage_ledger (learner_id, occurred_at) WHERE learner_id IS NOT NULL"
    )

    op.execute("""
        CREATE TABLE IF NOT EXISTS ai_budget_limits (
            id BIGSERIAL PRIMARY KEY,
            scope VARCHAR(32) NOT NULL,
            target_key VARCHAR(128) NOT NULL DEFAULT 'global',
            daily_limit_usd NUMERIC(14, 6) NULL,
            monthly_limit_usd NUMERIC(14, 6) NULL,
            emergency_kill_switch BOOLEAN NOT NULL DEFAULT false,
            enabled BOOLEAN NOT NULL DEFAULT false,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_ai_budget_scope_target UNIQUE (scope, target_key),
            CONSTRAINT ck_ai_budget_scope CHECK (scope IN ('global', 'module', 'provider', 'user')),
            CONSTRAINT ck_ai_budget_nonneg CHECK (
                (daily_limit_usd IS NULL OR daily_limit_usd >= 0) AND
                (monthly_limit_usd IS NULL OR monthly_limit_usd >= 0)
            )
        )
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS ai_budget_limits")
    op.execute("DROP TABLE IF EXISTS ai_usage_ledger")
    op.execute("DROP TABLE IF EXISTS ai_model_pricing")
