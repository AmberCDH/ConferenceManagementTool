"""Persistence for papers, mirroring PaperRepository in the class diagram."""

from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.auth.rbac import ROLE_AUTHOR, RoleService, role_service
from app.db import get_engine
from app.errors import Conflict, NotFound
from app.models.schema import Conference, Paper, Submission


class PaperRepository:
    def __init__(self, roles: RoleService | None = None):
        self.roles = roles or role_service

    def save(self, paper: Paper, *, conference_id: str | None = None) -> Paper:
        with Session(get_engine(), expire_on_commit=False) as session, session.begin():
            if conference_id is not None:
                now = _submission_time(session, conference_id, paper.user_id)
                paper.created_at = paper.updated_at = now

            session.add(paper)
            session.flush()
            self.roles.assign_role(session, paper.user_id, ROLE_AUTHOR)

            if conference_id is not None:
                session.add(Submission(
                    id=str(uuid4()),
                    user_id=paper.user_id,
                    paper_id=paper.id,
                    conference_id=conference_id,
                    created_at=paper.created_at,
                    updated_at=paper.updated_at,
                ))
        return paper

    def find_by_id(self, paper_id: str) -> Paper | None:
        with Session(get_engine(), expire_on_commit=False) as session:
            return session.get(Paper, paper_id)

    def update(
        self,
        paper_id: str,
        changes: dict[str, str | None],
        updated_at: datetime,
    ) -> Paper | None:
        # Write only the supplied fields: merging a detached Paper would copy values
        # read earlier and could restore fields another edit has since changed.
        with Session(get_engine(), expire_on_commit=False) as session, session.begin():
            result = session.execute(
                update(Paper)
                .where(Paper.id == paper_id)
                .values(**changes, updated_at=updated_at),
            )
            if cast(CursorResult, result).rowcount == 0:
                return None
            return session.get(Paper, paper_id)

    def update_owned(
        self,
        paper_id: str,
        owner: str,
        changes: dict[str, str | None],
        updated_at: datetime,
    ) -> Paper | None:
        with Session(get_engine(), expire_on_commit=False) as session, session.begin():
            result = session.execute(
                update(Paper)
                .where(Paper.id == paper_id, Paper.user_id == owner)
                .values(**changes, updated_at=updated_at, metadata_version=str(uuid4())),
            )
            if cast(CursorResult, result).rowcount == 0:
                return None
            return session.get(Paper, paper_id)


def _submission_time(session: Session, conference_id: str, author_id: str) -> datetime:
    # Serialize submissions for the conference so concurrent requests cannot exceed the limit.
    conference = session.get(Conference, conference_id, with_for_update=True)
    if conference is None or conference.user_id is None:
        raise NotFound("Conference not available for submissions.")

    now = datetime.now(UTC).replace(tzinfo=None)
    if now >= conference.deadline:
        raise Conflict("Submissions for this conference are closed.")

    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    count = session.scalar(
        select(func.count()).select_from(Submission).where(
            Submission.conference_id == conference_id,
            Submission.user_id == author_id,
            Submission.created_at >= day_start,
            Submission.created_at < day_start + timedelta(days=1),
        ),
    )
    if count is not None and count >= 3:
        raise Conflict("You can submit at most three papers to this conference per day.")
    return now
