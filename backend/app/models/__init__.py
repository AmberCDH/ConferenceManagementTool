"""Register application models so Alembic can discover their metadata."""

from app.models.schema import (
    Conference,
    Feedback,
    Paper,
    Role,
    Submission,
    User,
    UserRole,
)

__all__ = [
    "Conference",
    "Feedback",
    "Paper",
    "Role",
    "Submission",
    "User",
    "UserRole",
]