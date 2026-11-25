"""Require an author list on every paper.

Revision ID: 0004
Revises: 0003
"""

from alembic import op
import sqlalchemy as sa


revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    # Papers submitted before the API required authors carry no author data.
    # The uploader's account name is the only author source available, so use it;
    # fall back to the account id when the name is blank. This is irreversible:
    # downgrade only relaxes the column again.
    op.execute(sa.text(
        """
        UPDATE "Papers" AS p
        SET "authors" = COALESCE(
            NULLIF(btrim(concat_ws(' ', u."firstname", u."lastname")), ''),
            u."ID"
        )
        FROM "Users" AS u
        WHERE p."userId" = u."ID" AND p."authors" IS NULL
        """
    ))
    op.alter_column("Papers", "authors", existing_type=sa.Text(), nullable=False)


def downgrade():
    op.alter_column("Papers", "authors", existing_type=sa.Text(), nullable=True)
