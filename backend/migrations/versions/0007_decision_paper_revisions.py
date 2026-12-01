"""Bind recorded decisions to immutable versions of submitted papers."""

from alembic import op
import sqlalchemy as sa

revision = "0007_decision_paper_revisions"
down_revision = "0006_private_decisions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("Papers", sa.Column("metadata_version", sa.String(255), nullable=True))
    op.execute('UPDATE "Papers" SET metadata_version = "ID"')
    op.alter_column("Papers", "metadata_version", existing_type=sa.String(255), nullable=False)
    op.create_table(
        "decision_paper_revision",
        sa.Column("ID", sa.String(36), primary_key=True),
        sa.Column("paper_version", sa.String(255), nullable=False),
        sa.Column("pdf", sa.String(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("authors", sa.Text(), nullable=False),
        sa.Column("abstract", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("conclusion", sa.Text(), nullable=True),
    )
    op.add_column("Submission", sa.Column("decision_revision_id", sa.String(36), nullable=True))
    op.add_column("decision_audit", sa.Column("paper_revision_id", sa.String(36), nullable=True))
    op.create_foreign_key(
        "fk_submission_decision_revision", "Submission", "decision_paper_revision",
        ["decision_revision_id"], ["ID"],
    )
    op.create_foreign_key(
        "fk_audit_decision_revision", "decision_audit", "decision_paper_revision",
        ["paper_revision_id"], ["ID"],
    )


def downgrade():
    op.execute("LOCK TABLE decision_paper_revision IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM decision_paper_revision) THEN
                RAISE EXCEPTION 'Cannot downgrade while decision paper revisions exist';
            END IF;
        END $$;
    """)
    op.drop_constraint("fk_audit_decision_revision", "decision_audit", type_="foreignkey")
    op.drop_constraint("fk_submission_decision_revision", "Submission", type_="foreignkey")
    op.drop_column("decision_audit", "paper_revision_id")
    op.drop_column("Submission", "decision_revision_id")
    op.drop_table("decision_paper_revision")
    op.drop_column("Papers", "metadata_version")
