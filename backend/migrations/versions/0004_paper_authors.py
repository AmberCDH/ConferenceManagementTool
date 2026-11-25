"""Store the author list accepted by the paper submission API.

Revision ID: 0004_paper_authors
Revises: 0003_conference_deadlines
"""

from alembic import op
import sqlalchemy as sa


revision = "0004_paper_authors"
down_revision = "0003_conference_deadlines"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("Papers", sa.Column("authors", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("Papers", "authors")
