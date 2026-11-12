"""Persistence for papers, mirroring PaperRepository in the class diagram."""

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

    def update(self, paper: Paper) -> Paper:
        with Session(get_engine(), expire_on_commit=False) as session, session.begin():
            merged = session.merge(paper)
            session.flush()
            return merged
