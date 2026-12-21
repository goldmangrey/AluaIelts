"""Add durable AI generation reservations; defaults remain disabled."""

from alembic import op

revision = "20261121_0015"
down_revision = "20261120_0014"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
CREATE TABLE ai_review_quota_gate (
	id SERIAL NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_ai_quota_singleton CHECK (id=1)
)

""")
    op.execute("""
CREATE TABLE ai_review_budget_reservations (
	ticket_id UUID NOT NULL, 
	scope VARCHAR(16) NOT NULL, 
	claim_identity VARCHAR(64) NOT NULL, 
	fence INTEGER NOT NULL, 
	module VARCHAR(16) NOT NULL, 
	owner VARCHAR(100) NOT NULL, 
	admitted_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	active_until TIMESTAMP WITH TIME ZONE NOT NULL, 
	released_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (ticket_id), 
	CONSTRAINT ck_ai_budget_scope CHECK (scope IN ('personal','shared')), 
	CONSTRAINT ck_ai_budget_module CHECK (module IN ('reading','listening')), 
	CONSTRAINT ck_ai_budget_fence CHECK (fence>=1), 
	CONSTRAINT ck_ai_budget_deadline CHECK (active_until>admitted_at)
)

""")
    op.execute(
        """CREATE INDEX ix_ai_budget_active ON ai_review_budget_reservations (active_until)"""
    )
    op.execute("""CREATE INDEX ix_ai_budget_window ON ai_review_budget_reservations (admitted_at,
        owner)""")
    op.execute("""INSERT INTO ai_review_quota_gate (id) VALUES (1)""")


def downgrade():
    op.drop_table("ai_review_budget_reservations")
    op.drop_table("ai_review_quota_gate")
