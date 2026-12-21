"""Add partial index for ai_review_budget_reservations settlement."""

from alembic import op

revision = "20261207_0016"
down_revision = "20261121_0015"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "CREATE INDEX ix_ai_budget_unreleased ON ai_review_budget_reservations "
        "(scope, claim_identity, fence) WHERE released_at IS NULL"
    )


def downgrade():
    op.execute("DROP INDEX ix_ai_budget_unreleased")
