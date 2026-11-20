"""Application tables from the Task 2.1 ERD."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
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
    decision: Mapped[str | None] = mapped_column("desicion", String(255))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime)

class Conference(Base):
    __tablename__ = "Conference"

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    user_id: Mapped[str] = mapped_column("userId", String(255), ForeignKey("Users.ID"))
    deadline: Mapped[datetime] = mapped_column(DateTime)
    website: Mapped[str | None] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime)

class Submission(Base):
    __tablename__ = "Submission"

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    user_id: Mapped[str] = mapped_column("userId", String(255), ForeignKey("Users.ID"))
    paper_id: Mapped[str] = mapped_column("paperId", String(255), ForeignKey("Papers.ID"))
    conference_id: Mapped[str] = mapped_column(
        "conferenceId", String(255), ForeignKey("Conference.ID", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime)

class Feedback(Base):
    __tablename__ = "Feedback"

    id: Mapped[str] = mapped_column("ID", String(255), primary_key=True)
    user_id: Mapped[str] = mapped_column("userId", String(255), ForeignKey("Users.ID"))
    paper_id: Mapped[str] = mapped_column("paperId", String(255), ForeignKey("Papers.ID"))
    score: Mapped[int | None]
    commentary: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime)
