"""Allow conferences to be created before chair login is connected."""

from alembic import op
import sqlalchemy as sa


revision = "0005_allow_unowned_conferences"
down_revision = "0004_paper_authors"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("Conference", "userId", existing_type=sa.String(255), nullable=True)


def downgrade():
    op.alter_column("Conference", "userId", existing_type=sa.String(255), nullable=False)
