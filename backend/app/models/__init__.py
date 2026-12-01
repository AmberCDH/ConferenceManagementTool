"""Register application models so Alembic can discover their metadata."""

from app.models.schema import (
    Conference,
    ConferenceDeadlineAudit,
    DecisionAudit,
    DecisionPaperRevision,
    Feedback,
    Paper,
    Role,
    Submission,
    User,
    UserRole,
)

__all__ = [
    "Conference",
    "ConferenceDeadlineAudit",
    "DecisionAudit",
    "DecisionPaperRevision",
    "Feedback",
    "Paper",
    "Role",
    "Submission",
    "User",
    "UserRole",
]
