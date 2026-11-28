"""Paper business rules, mirroring PaperService in the class diagram."""

from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from app.errors import ValidationError
from app.models.paper import CreatePaper
from app.models.schema import Paper
from app.repositories.paper_repository import PaperRepository


class PaperDecision(StrEnum):
    """States of the decision recorded on a paper."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


# State pattern for Papers.desicion: this table declares every allowed transition and
# decide() is the only method that performs one. Author-facing updates cannot touch the
# column, a repeated state is a no-op so a retried reviewer request still succeeds, and
# accepted/rejected are terminal. The reviewer route will call decide() once roles exist.
ALLOWED_DECISIONS = {
    PaperDecision.PENDING: frozenset({PaperDecision.ACCEPTED, PaperDecision.REJECTED}),
    PaperDecision.ACCEPTED: frozenset(),
    PaperDecision.REJECTED: frozenset(),
}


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
            decision=PaperDecision.PENDING.value,
            created_at=now,
            updated_at=now,
        )
        return self.repository.save(paper, conference_id=create.conference_id)

    def decide(self, paper_id: str, decision: str) -> Paper | None:
        # TODO(auth): expose this through a reviewer route after checking the role and
        # that the reviewer is assigned to the paper's conference.
        paper = self.repository.find_by_id(paper_id)
        if paper is None:
            return None
        target = _next_decision(paper.decision, decision)
        if target == paper.decision:
            return paper
        return self.repository.update(paper_id, {"decision": target}, _utc_now())

    def update_paper(
        self, paper_id: str, owner: str, changes: dict[str, str | None],
    ) -> Paper | None:
        return self.repository.update_owned(paper_id, owner, changes, _utc_now())


def _next_decision(current: str | None, requested: str) -> str:
    state = _decision(current)
    target = _decision(requested)
    if target == state:
        return state.value
    if target not in ALLOWED_DECISIONS[state]:
        raise ValidationError(
            f"cannot change the decision from {state.value} to {target.value}",
        )
    return target.value


def _decision(value: str | None) -> PaperDecision:
    if value is None:
        return PaperDecision.PENDING
    try:
        return PaperDecision(value)
    except ValueError:
        raise ValidationError("unknown decision") from None


def _utc_now() -> datetime:
    # The ERD stores timezone-naive timestamps in UTC.
    return datetime.now(UTC).replace(tzinfo=None)
