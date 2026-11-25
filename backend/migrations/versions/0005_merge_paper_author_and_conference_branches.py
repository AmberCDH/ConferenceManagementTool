"""Merge the paper-author and conference branches into a single head.

Revision ID: 0005
Revises: 0004, 0004_allow_unowned_conferences
"""

revision = "0005"
down_revision = ("0004", "0004_allow_unowned_conferences")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
