"""US-09: private decision release state and SR-10 audit records."""
from alembic import op
import sqlalchemy as sa

revision = "0006_private_decisions"
down_revision = "0006_submission_conference"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("Submission", sa.Column("decisionReleasedAt", sa.DateTime(), nullable=True))
    op.create_table(
        "decision_audit",
        sa.Column("ID", sa.String(255), primary_key=True),
        sa.Column("actor_id", sa.String(255), sa.ForeignKey("Users.ID"), nullable=False),
        sa.Column("submission_id", sa.String(255), sa.ForeignKey("Submission.ID"), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("action IN ('accepted', 'rejected')", name="ck_decision_audit_action"),
    )


def downgrade():
    # Refuse to drop the audit table while it contains recorded decisions.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM decision_audit) THEN
                RAISE EXCEPTION 'Cannot downgrade while decision audit records exist';
            END IF;
        END $$;
    """)
    op.drop_table("decision_audit")
    op.drop_column("Submission", "decisionReleasedAt")
