"""Add RBAC tables, fix Conference-Submission FK, and allow draft Feedback rows."""

from alembic import op
import sqlalchemy as sa


revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    roles_table = op.create_table(
        "Roles",
        sa.Column("ID", sa.String(50), primary_key=True),
        sa.Column("role", sa.String(50), nullable=False, unique=True),
    )

    op.create_table(
        "UsersRoles",
        sa.Column("ID", sa.String(255), primary_key=True),
        sa.Column(
            "userId",
            sa.String(255),
            sa.ForeignKey("Users.ID", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "roleId",
            sa.String(50),
            sa.ForeignKey("Roles.ID", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.UniqueConstraint("userId", "roleId", name="uq_users_roles_user_role"),
    )
    op.create_index("ix_users_roles_userId", "UsersRoles", ["userId"])

    op.bulk_insert(
        roles_table,
        [
            {"ID": "chair", "role": "chair"},
            {"ID": "author", "role": "author"},
            {"ID": "reviewer", "role": "reviewer"},
        ],
    )

    op.drop_column("Conference", "SubmissionId")
    op.add_column(
        "Submission",
        sa.Column(
            "conferenceId",
            sa.String(255),
            sa.ForeignKey("Conference.ID", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    op.create_index("ix_submission_conferenceId", "Submission", ["conferenceId"])

    op.alter_column("Feedback", "score", existing_type=sa.Integer(), nullable=True)
    op.alter_column(
        "Feedback", "commentary", existing_type=sa.String(255), nullable=True
    )


def downgrade():
    op.alter_column(
        "Feedback", "commentary", existing_type=sa.String(255), nullable=False
    )
    op.alter_column("Feedback", "score", existing_type=sa.Integer(), nullable=False)

    op.drop_index("ix_submission_conferenceId", table_name="Submission")
    op.drop_column("Submission", "conferenceId")
    op.add_column(
        "Conference",
        sa.Column("SubmissionId", sa.String(255), sa.ForeignKey("Submission.ID")),
    )

    op.drop_index("ix_users_roles_userId", table_name="UsersRoles")
    op.drop_table("UsersRoles")
    op.drop_table("Roles")