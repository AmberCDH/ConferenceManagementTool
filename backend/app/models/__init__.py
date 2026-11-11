"""Register application models so Alembic can discover their metadata."""

from app.models.schema import Conference, Feedback, Paper, Submission, User

__all__ = ["Conference", "Feedback", "Paper", "Submission", "User"]
