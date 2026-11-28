"""Match the table and column definitions in the Task 2.1 ERD."""

from alembic import op
import sqlalchemy as sa


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

OLD_TABLES = (
    "feedback", "review_assignments", "decisions", "submissions", "committee_members",
    "co_authors", "papers", "conferences", "audit_logs", "users",
)
ERD_TABLES = ("Feedback", "Conference", "Submission", "Papers", "Users")


def require_empty(tables):
    # Hold exclusive locks while checking and replacing tables so concurrent writes cannot
    # race the drop.
    table_list = ", ".join(f'"{table}"' for table in tables)
    # Interpolated names come from this module's fixed ERD constants, never request data.
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query, python.lang.security.audit.formatted-sql-query.formatted-sql-query
    op.execute(f"LOCK TABLE {table_list} IN ACCESS EXCLUSIVE MODE")
    checks = "\n".join(
        f'''IF EXISTS (SELECT 1 FROM "{table}") THEN
            RAISE EXCEPTION 'Schema replacement requires empty tables. {table} contains records.';
        END IF;'''
        for table in tables
    )
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query, python.lang.security.audit.formatted-sql-query.formatted-sql-query
    op.execute(f"DO $$ BEGIN\n{checks}\nEND $$")


def upgrade():
    require_empty(OLD_TABLES)
    for table in OLD_TABLES:
        op.drop_table(table)

    op.create_table(
        "Users",
        sa.Column("ID", sa.String(255), primary_key=True),
        sa.Column("firstname", sa.String(255), nullable=False),
        sa.Column("lastname", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("createdAt", sa.DateTime(), nullable=False),
        sa.Column("updatedAt", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "Papers",
        sa.Column("ID", sa.String(255), primary_key=True),
        sa.Column("userId", sa.String(255), sa.ForeignKey("Users.ID"), nullable=False),
        sa.Column("pdf", sa.String(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("abstract", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text()),
        sa.Column("conclusion", sa.Text()),
        sa.Column("desicion", sa.String(255)),
        sa.Column("createdAt", sa.DateTime(), nullable=False),
        sa.Column("updatedAt", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "Submission",
        sa.Column("ID", sa.String(255), primary_key=True),
        sa.Column("userId", sa.String(255), sa.ForeignKey("Users.ID"), nullable=False),
        sa.Column("paperId", sa.String(255), sa.ForeignKey("Papers.ID"), nullable=False),
        sa.Column("createdAt", sa.DateTime(), nullable=False),
        sa.Column("updatedAt", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "Conference",
        sa.Column("ID", sa.String(255), primary_key=True),
        sa.Column("userId", sa.String(255), sa.ForeignKey("Users.ID"), nullable=False),
        sa.Column("SubmissionId", sa.String(255), sa.ForeignKey("Submission.ID")),
        sa.Column("deadline", sa.DateTime(), nullable=False),
        sa.Column("website", sa.String(255)),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("createdAt", sa.DateTime(), nullable=False),
        sa.Column("updatedAt", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "Feedback",
        sa.Column("ID", sa.String(255), primary_key=True),
        sa.Column("userId", sa.String(255), sa.ForeignKey("Users.ID"), nullable=False),
        sa.Column("paperId", sa.String(255), sa.ForeignKey("Papers.ID"), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("commentary", sa.String(255), nullable=False),
        sa.Column("createdAt", sa.DateTime(), nullable=False),
        sa.Column("updatedAt", sa.DateTime(), nullable=False),
    )


def downgrade():
    require_empty(ERD_TABLES)
    for table in ERD_TABLES:
        op.drop_table(table)
    script = op.get_context().script
    assert script is not None
    previous = script.get_revision(down_revision)
    assert previous is not None
    previous.module.upgrade()
