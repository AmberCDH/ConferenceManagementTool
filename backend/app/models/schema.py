"""Application tables from the Task 2.1 ERD."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class User(Base):
    __tablename__ = "Users"

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    firstname: Mapped[str] = mapped_column(String(255))
    lastname: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime)


class Role(Base):
    __tablename__ = "Roles"

    id: Mapped[str] = mapped_column("ID", String(50), primary_key=True)
    role: Mapped[str] = mapped_column(String(50), unique=True)


class UserRole(Base):
    __tablename__ = "UsersRoles"
    __table_args__ = (
        UniqueConstraint("userId", "roleId", name="uq_users_roles_user_role"),
        Index("ix_users_roles_userId", "userId"),
    )

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        "userId", String(255), ForeignKey("Users.ID", ondelete="CASCADE")
    )
    role_id: Mapped[str] = mapped_column(
        "roleId", String(50), ForeignKey("Roles.ID", ondelete="CASCADE")
    )


class Paper(Base):
    __tablename__ = "Papers"

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    user_id: Mapped[str] = mapped_column("userId", String(255), ForeignKey("Users.ID"))
    pdf: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String(255))
    abstract: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    conclusion: Mapped[str | None] = mapped_column(Text)
    authors: Mapped[str] = mapped_column(Text)
    decision: Mapped[str | None] = mapped_column("desicion", String(255))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime)
    metadata_version: Mapped[str] = mapped_column(String(255), default=lambda: str(uuid4()))


class Submission(Base):
    __tablename__ = "Submission"
    __table_args__ = (Index("ix_submission_conference_id", "conferenceId"),)

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    user_id: Mapped[str] = mapped_column("userId", String(255), ForeignKey("Users.ID"))
    paper_id: Mapped[str] = mapped_column("paperId", String(255), ForeignKey("Papers.ID"))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime)
    conference_id: Mapped[str | None] = mapped_column(
        "conferenceId", String(255), ForeignKey("Conference.ID", name="fk_submission_conference"),
    )
    status: Mapped[str] = mapped_column(String(32), server_default="pending")
    decision_released_at: Mapped[datetime | None] = mapped_column("decisionReleasedAt", DateTime)
    decision_revision_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("decision_paper_revision.ID", name="fk_submission_decision_revision"),
    )


class Conference(Base):
    __tablename__ = "Conference"
    __table_args__ = (
        CheckConstraint('"reviewDeadline" > deadline', name="ck_conference_deadline_order"),
    )

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    user_id: Mapped[str | None] = mapped_column("userId", String(255), ForeignKey("Users.ID"))
    deadline: Mapped[datetime] = mapped_column(DateTime)
    website: Mapped[str | None] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime)
    review_deadline: Mapped[datetime | None] = mapped_column("reviewDeadline", DateTime)


class ConferenceDeadlineAudit(Base):
    __tablename__ = "conference_deadline_audit"

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    conference_id: Mapped[str] = mapped_column(String(255), ForeignKey("Conference.ID"))
    actor_id: Mapped[str] = mapped_column(String(255), ForeignKey("Users.ID"))
    action: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Feedback(Base):
    __tablename__ = "Feedback"

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    user_id: Mapped[str] = mapped_column("userId", String(255), ForeignKey("Users.ID"))
    paper_id: Mapped[str] = mapped_column("paperId", String(255), ForeignKey("Papers.ID"))
    score: Mapped[int | None]
    commentary: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime)


class DecisionAudit(Base):
    """SR-10: immutable through the application; no paper content or personal details."""
    __tablename__ = "decision_audit"
    __table_args__ = (CheckConstraint("action IN ('accepted', 'rejected')", name="ck_decision_audit_action"),)

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(255), ForeignKey("Users.ID"))
    submission_id: Mapped[str] = mapped_column(String(255), ForeignKey("Submission.ID"))
    action: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    paper_revision_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("decision_paper_revision.ID", name="fk_audit_decision_revision"),
    )


class DecisionPaperRevision(Base):
    """Immutable paper metadata attached to a recorded conference decision."""
    __tablename__ = "decision_paper_revision"

    id: Mapped[str] = mapped_column("ID", String(36), primary_key=True)
    paper_version: Mapped[str] = mapped_column(String(255))
    pdf: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String(255))
    authors: Mapped[str] = mapped_column(Text)
    abstract: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    conclusion: Mapped[str | None] = mapped_column(Text)
