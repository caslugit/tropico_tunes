"""valida nota das avaliações

Revision ID: 4b82f9d10a31
Revises: 886362e8f35f
"""

from alembic import op


revision = "4b82f9d10a31"
down_revision = "886362e8f35f"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("reviews") as batch_op:
        batch_op.create_check_constraint("ck_review_rating_range", "rating BETWEEN 1 AND 5")


def downgrade():
    with op.batch_alter_table("reviews") as batch_op:
        batch_op.drop_constraint("ck_review_rating_range", type_="check")
