"""Application tables from the Task 2.1 ERD."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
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


class Feedback(Base):
    __tablename__ = "Feedback"

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    user_id: Mapped[str] = mapped_column("userId", String(255), ForeignKey("Users.ID"))
    paper_id: Mapped[str] = mapped_column("paperId", String(255), ForeignKey("Papers.ID"))
    score: Mapped[int]
    commentary: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime)
