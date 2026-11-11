"""initial application schema

Revision ID: 0001
Revises: none
"""
from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('external_identity_id', sa.String(length=255), nullable=True),
        sa.Column('first_name', sa.String(length=100), nullable=False),
        sa.Column('last_name', sa.String(length=100), nullable=False),
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('external_identity_id')
    )
    op.create_index('uq_users_email_lower', 'users', [sa.literal_column('lower(email)')], unique=True)
    op.create_table('audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=100), nullable=False),
        sa.Column('resource_type', sa.String(length=50), nullable=False),
        sa.Column('resource_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_logs_actor_id'), 'audit_logs', ['actor_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_created_at'), 'audit_logs', ['created_at'], unique=False)
    op.create_table('conferences',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('chair_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), server_default='', nullable=False),
        sa.Column('submission_deadline', sa.DateTime(timezone=True), nullable=False),
        sa.Column('review_deadline', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('review_deadline >= submission_deadline', name='ck_conference_deadlines'),
        sa.ForeignKeyConstraint(['chair_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_conferences_chair_id'), 'conferences', ['chair_id'], unique=False)
    op.create_table('papers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('uploaded_by_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.Text(), nullable=False),
        sa.Column('abstract', sa.Text(), nullable=False),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('conclusion', sa.Text(), nullable=True),
        sa.Column('storage_key', sa.String(length=512), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['uploaded_by_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('storage_key')
    )
    op.create_index(op.f('ix_papers_uploaded_by_id'), 'papers', ['uploaded_by_id'], unique=False)
    op.create_table('co_authors',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('paper_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.ForeignKeyConstraint(['paper_id'], ['papers.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('paper_id', 'user_id', name='uq_coauthor_paper_user')
    )
    op.create_index(op.f('ix_co_authors_user_id'), 'co_authors', ['user_id'], unique=False)
    op.create_index('uq_coauthor_paper_email_lower', 'co_authors', ['paper_id', sa.literal_column('lower(email)')], unique=True)
    op.create_table('committee_members',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('conference_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['conference_id'], ['conferences.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('conference_id', 'user_id', name='uq_committee_conference_user'),
        sa.UniqueConstraint('id', 'conference_id', name='uq_committee_id_conference')
    )
    op.create_index(op.f('ix_committee_members_user_id'), 'committee_members', ['user_id'], unique=False)
    op.create_table('submissions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('conference_id', sa.Integer(), nullable=False),
        sa.Column('paper_id', sa.Integer(), nullable=False),
        sa.Column('author_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=20), server_default='submitted', nullable=False),
        sa.Column('submitted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('withdrawn_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("(status = 'submitted' AND withdrawn_at IS NULL) OR (status = 'withdrawn' AND withdrawn_at IS NOT NULL)", name='ck_submission_withdrawal'),
        sa.CheckConstraint("status IN ('submitted', 'withdrawn')", name='ck_submission_status'),
        sa.CheckConstraint('withdrawn_at >= submitted_at', name='ck_submission_withdrawal_time'),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['conference_id'], ['conferences.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['paper_id'], ['papers.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('conference_id', 'paper_id', name='uq_submission_conference_paper'),
        sa.UniqueConstraint('id', 'conference_id', name='uq_submission_id_conference')
    )
    op.create_index(op.f('ix_submissions_author_id'), 'submissions', ['author_id'], unique=False)
    op.create_index(op.f('ix_submissions_paper_id'), 'submissions', ['paper_id'], unique=False)
    op.create_table('decisions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('submission_id', sa.Integer(), nullable=False),
        sa.Column('decided_by_id', sa.Integer(), nullable=False),
        sa.Column('outcome', sa.String(length=20), nullable=False),
        sa.Column('decided_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('released_by_id', sa.Integer(), nullable=True),
        sa.Column('released_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("outcome IN ('accepted', 'rejected')", name='ck_decision_outcome'),
        sa.CheckConstraint('(released_at IS NULL AND released_by_id IS NULL) OR (released_at IS NOT NULL AND released_by_id IS NOT NULL)', name='ck_decision_release'),
        sa.CheckConstraint('released_at >= decided_at', name='ck_decision_release_time'),
        sa.ForeignKeyConstraint(['decided_by_id'], ['users.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['released_by_id'], ['users.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['submission_id'], ['submissions.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('submission_id')
    )
    op.create_index(op.f('ix_decisions_decided_by_id'), 'decisions', ['decided_by_id'], unique=False)
    op.create_index(op.f('ix_decisions_released_by_id'), 'decisions', ['released_by_id'], unique=False)
    op.create_table('review_assignments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('conference_id', sa.Integer(), nullable=False),
        sa.Column('submission_id', sa.Integer(), nullable=False),
        sa.Column('committee_member_id', sa.Integer(), nullable=False),
        sa.Column('assigned_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['committee_member_id', 'conference_id'], ['committee_members.id', 'committee_members.conference_id'], name='fk_assignment_committee_conference', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['submission_id', 'conference_id'], ['submissions.id', 'submissions.conference_id'], name='fk_assignment_submission_conference', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('submission_id', 'committee_member_id', name='uq_assignment_submission_member')
    )
    op.create_index('ix_assignment_member_conference', 'review_assignments', ['committee_member_id', 'conference_id'], unique=False)
    op.create_table('feedback',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('review_assignment_id', sa.Integer(), nullable=False),
        sa.Column('score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('commentary', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['review_assignment_id'], ['review_assignments.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('review_assignment_id')
    )


def downgrade():
    # Destructive: only use on a disposable database or with a verified backup.
    op.drop_table('feedback')
    op.drop_index('ix_assignment_member_conference', table_name='review_assignments')
    op.drop_table('review_assignments')
    op.drop_index(op.f('ix_decisions_released_by_id'), table_name='decisions')
    op.drop_index(op.f('ix_decisions_decided_by_id'), table_name='decisions')
    op.drop_table('decisions')
    op.drop_index(op.f('ix_submissions_paper_id'), table_name='submissions')
    op.drop_index(op.f('ix_submissions_author_id'), table_name='submissions')
    op.drop_table('submissions')
    op.drop_index(op.f('ix_committee_members_user_id'), table_name='committee_members')
    op.drop_table('committee_members')
    op.drop_index('uq_coauthor_paper_email_lower', table_name='co_authors')
    op.drop_index(op.f('ix_co_authors_user_id'), table_name='co_authors')
    op.drop_table('co_authors')
    op.drop_index(op.f('ix_papers_uploaded_by_id'), table_name='papers')
    op.drop_table('papers')
    op.drop_index(op.f('ix_conferences_chair_id'), table_name='conferences')
    op.drop_table('conferences')
    op.drop_index(op.f('ix_audit_logs_created_at'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_actor_id'), table_name='audit_logs')
    op.drop_table('audit_logs')
    op.drop_index('uq_users_email_lower', table_name='users')
    op.drop_table('users')
