"""Paper business rules, mirroring PaperService in the class diagram."""

from datetime import UTC, datetime
from uuid import uuid4

from app.models.paper import CreatePaper
from app.models.schema import Paper
from app.repositories.paper_repository import PaperRepository


class PaperService:
    def __init__(self, repository: PaperRepository | None = None):
        self.repository = repository or PaperRepository()

    def create_paper(self, create: CreatePaper) -> Paper:
        now = _utc_now()
        paper = Paper(
            id=str(uuid4()),
            user_id=create.user_id,
            pdf=create.pdf,
            title=create.title,
            abstract=create.abstract,
            summary=create.summary,
            conclusion=create.conclusion,
            authors=create.authors,
            decision=create.decision,
            created_at=now,
            updated_at=now,
        )
        return self.repository.save(paper)

    def update_paper(self, paper_id: str, changes: dict[str, str | None]) -> Paper | None:
        paper = self.repository.find_by_id(paper_id)
        if paper is None:
            return None
        for field, value in changes.items():
            setattr(paper, field, value)
        paper.updated_at = _utc_now()
        return self.repository.update(paper)


def _utc_now() -> datetime:
    # The ERD stores timezone-naive timestamps in UTC.
    return datetime.now(UTC).replace(tzinfo=None)
