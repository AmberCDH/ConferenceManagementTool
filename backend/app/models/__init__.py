"""Register application models so Alembic can discover their metadata."""

from app.models.schema import (
    Conference, ConferenceDeadlineAudit, DecisionAudit, DecisionPaperRevision, Feedback, Paper, Submission, User,
)

__all__ = [
    "Conference", "ConferenceDeadlineAudit", "DecisionAudit", "DecisionPaperRevision",
    "Feedback", "Paper", "Submission", "User",
]
