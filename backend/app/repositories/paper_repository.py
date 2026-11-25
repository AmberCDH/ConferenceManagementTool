"""Persistence for papers, mirroring PaperRepository in the class diagram."""

from datetime import datetime
from typing import cast

from sqlalchemy import update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models.schema import Paper


class PaperRepository:
    def save(self, paper: Paper) -> Paper:
        with Session(get_engine(), expire_on_commit=False) as session, session.begin():
            session.add(paper)
            session.flush()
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
                .values(**changes, updated_at=updated_at),
            )
            if cast(CursorResult, result).rowcount == 0:
                return None
            return session.get(Paper, paper_id)
