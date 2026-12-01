"""Record conference deadline changes for SR-10."""

from alembic import op
import sqlalchemy as sa

revision = "0007_conference_deadline_audit"
down_revision = "0006_submission_conference"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "conference_deadline_audit",
        sa.Column("ID", sa.String(255), primary_key=True),
        sa.Column("conference_id", sa.String(255), sa.ForeignKey("Conference.ID"), nullable=False),
        sa.Column("actor_id", sa.String(255), sa.ForeignKey("Users.ID"), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


def downgrade():
    op.execute("LOCK TABLE conference_deadline_audit IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM conference_deadline_audit) THEN
                RAISE EXCEPTION 'Cannot downgrade while conference deadline audit records exist';
            END IF;
        END $$;
    """)
    op.drop_table("conference_deadline_audit")
