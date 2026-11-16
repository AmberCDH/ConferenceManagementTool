"""Store the conference and status on each submission."""

from alembic import op
import sqlalchemy as sa


revision = "0005_submission_conference"
down_revision = "0004_allow_unowned_conferences"
branch_labels = None
depends_on = None


def upgrade():
    op.execute('LOCK TABLE "Conference" IN ACCESS EXCLUSIVE MODE')
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM "Conference"
                WHERE "SubmissionId" IS NOT NULL
                GROUP BY "SubmissionId" HAVING count(*) > 1
            ) THEN
                RAISE EXCEPTION 'A legacy submission is linked to multiple conferences';
            END IF;
        END
        $$;
    """)
    op.add_column("Submission", sa.Column("conferenceId", sa.String(255), nullable=True))
    op.add_column("Submission", sa.Column("status", sa.String(32), nullable=False, server_default="pending"))
    op.execute("""
        UPDATE "Submission" AS submission
        SET "conferenceId" = conference."ID"
        FROM "Conference" AS conference
        WHERE conference."SubmissionId" = submission."ID"
    """)
    # Copy legacy decisions only when the paper identifies one submission.
    op.execute("""
        UPDATE "Submission" AS submission
        SET status = paper.desicion
        FROM "Papers" AS paper
        WHERE paper."ID" = submission."paperId"
          AND submission."conferenceId" IS NOT NULL
          AND paper.desicion IN ('accepted', 'rejected')
          AND NOT EXISTS (
              SELECT 1 FROM "Submission" AS other
              WHERE other."paperId" = paper."ID" AND other."ID" <> submission."ID"
          )
    """)
    op.create_foreign_key("fk_submission_conference", "Submission", "Conference", ["conferenceId"], ["ID"])
    op.create_index("ix_submission_conference_id", "Submission", ["conferenceId"])
    op.drop_column("Conference", "SubmissionId")


def downgrade():
    op.execute('LOCK TABLE "Submission" IN ACCESS EXCLUSIVE MODE')
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM "Submission"
                WHERE "conferenceId" IS NOT NULL
                GROUP BY "conferenceId" HAVING count(*) > 1
            ) THEN
                RAISE EXCEPTION 'The previous schema can only store one submission per conference';
            END IF;
        END
        $$;
    """)
    op.add_column("Conference", sa.Column("SubmissionId", sa.String(255), sa.ForeignKey("Submission.ID")))
    op.execute("""
        UPDATE "Conference" AS conference
        SET "SubmissionId" = submission."ID"
        FROM "Submission" AS submission
        WHERE submission."conferenceId" = conference."ID"
    """)
    op.drop_index("ix_submission_conference_id", table_name="Submission")
    op.drop_constraint("fk_submission_conference", "Submission", type_="foreignkey")
    op.drop_column("Submission", "status")
    op.drop_column("Submission", "conferenceId")
