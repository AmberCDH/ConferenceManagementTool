"""Register application models so Alembic can discover their metadata."""

from app.models.schema import Conference, DecisionAudit, DecisionPaperRevision, Feedback, Paper, Submission, User

__all__ = ["Conference", "DecisionAudit", "DecisionPaperRevision", "Feedback", "Paper", "Submission", "User"]
