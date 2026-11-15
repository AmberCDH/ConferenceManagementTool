"""Add the conference review deadline while preserving existing conferences."""

from alembic import op
import sqlalchemy as sa


revision = "0003_conference_deadlines"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("Conference", sa.Column("reviewDeadline", sa.DateTime(), nullable=True))
    op.create_check_constraint(
        "ck_conference_deadline_order", "Conference", '"reviewDeadline" > deadline',
    )


def downgrade():
    op.drop_constraint("ck_conference_deadline_order", "Conference", type_="check")
    op.drop_column("Conference", "reviewDeadline")
