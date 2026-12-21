"""Permit separately validated real-source reviews; preserve synthetic contracts."""

from alembic import op

revision = "20261117_0013"
down_revision = "20261117_0012"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_shared_review_quality", "shared_ai_reviews", type_="check")
    op.create_check_constraint(
        "ck_shared_review_quality",
        "shared_ai_reviews",
        "quality_status IN ('synthetic_validated','source_validated')",
    )


def downgrade():
    # Refuse destructive rollback if real rows exist; never erase historical reviews.
    op.create_check_constraint(
        "ck_shared_review_synthetic_rollback",
        "shared_ai_reviews",
        "quality_status = 'synthetic_validated'",
    )
    op.drop_constraint("ck_shared_review_quality", "shared_ai_reviews", type_="check")
    op.create_check_constraint(
        "ck_shared_review_quality", "shared_ai_reviews", "quality_status = 'synthetic_validated'"
    )
    op.drop_constraint("ck_shared_review_synthetic_rollback", "shared_ai_reviews", type_="check")
