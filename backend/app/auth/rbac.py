"""Role-based and resource-ownership authorization policies and Flask decorators."""

from functools import wraps
import uuid

from flask import g
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.errors import Forbidden, Unauthorized
from app.models.schema import Conference, Feedback, Role, Submission, UserRole

ROLE_CHAIR = "chair"
ROLE_AUTHOR = "author"
ROLE_REVIEWER = "reviewer"


class RoleService:
    """Encapsulates role-based access control, ownership checks, and role assignment."""

    # -----------------------------------------------------------------------
    # Pure policy methods (no Flask dependency)
    # -----------------------------------------------------------------------

    def user_has_role(self, session: Session, user_id: str, role_name: str) -> bool:
        """Return True if user_id holds role_name in UsersRoles."""
        stmt = (
            select(UserRole.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(UserRole.user_id == user_id, Role.role == role_name)
        )
        return session.execute(stmt).first() is not None

    def can_access_conference(self, session: Session, user_id: str, conference_id: str) -> bool:
        """User owns the conference AND holds the chair role."""
        if not self.user_has_role(session, user_id, ROLE_CHAIR):
            return False
        stmt = select(Conference.id).where(
            Conference.id == conference_id,
            Conference.user_id == user_id,
        )
        return session.execute(stmt).first() is not None

    def can_access_submission(self, session: Session, user_id: str, submission_id: str) -> bool:
        """User owns the submission AND holds the author role."""
        if not self.user_has_role(session, user_id, ROLE_AUTHOR):
            return False
        stmt = select(Submission.id).where(
            Submission.id == submission_id,
            Submission.user_id == user_id,
        )
        return session.execute(stmt).first() is not None

    def can_access_review(
        self, session: Session, user_id: str, conference_id: str, paper_id: str,
    ) -> bool:
        """User is assigned in Feedback for paper_id in conference_id AND holds reviewer role."""
        if not self.user_has_role(session, user_id, ROLE_REVIEWER):
            return False
        stmt = (
            select(Feedback.id)
            .join(Submission, Submission.paper_id == Feedback.paper_id)
            .where(
                Feedback.user_id == user_id,
                Feedback.paper_id == paper_id,
                Submission.conference_id == conference_id,
            )
        )
        return session.execute(stmt).first() is not None

    def assign_role(self, session: Session, user_id: str, role_id: str) -> None:
        """Grant role_id to user_id within the caller's transaction if not already assigned."""
        exists = session.execute(
            select(UserRole.id).where(
                UserRole.user_id == user_id,
                UserRole.role_id == role_id,
            )
        ).first()
        if not exists:
            session.add(
                UserRole(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    role_id=role_id,
                )
            )

    # -----------------------------------------------------------------------
    # Flask route decorators (use AFTER @login_required)
    # -----------------------------------------------------------------------

    @staticmethod
    def _current_user_id() -> str | None:
        claims = getattr(g, "claims", None)
        return claims.get("sub") if isinstance(claims, dict) else None

    def require_chair(self, conference_id_param: str = "conference_id"):
        """Enforce needing Chair role on a route with a conference_id URL parameter."""

        def decorator(view):
            @wraps(view)
            def wrapper(*args, **kwargs):
                user_id = self._current_user_id()
                if not user_id:
                    raise Unauthorized("Unauthorized")
                conference_id = kwargs.get(conference_id_param)
                if not conference_id:
                    raise Forbidden("Forbidden")
                with Session(get_engine()) as session:
                    if not self.can_access_conference(session, user_id, conference_id):
                        raise Forbidden("Forbidden")
                return view(*args, **kwargs)

            return wrapper

        return decorator

    def require_author(self, submission_id_param: str = "submission_id"):
        """Enforce needing Author role on a route with a submission_id URL parameter."""

        def decorator(view):
            @wraps(view)
            def wrapper(*args, **kwargs):
                user_id = self._current_user_id()
                if not user_id:
                    raise Unauthorized("Unauthorized")
                submission_id = kwargs.get(submission_id_param)
                if not submission_id:
                    raise Forbidden("Forbidden")
                with Session(get_engine()) as session:
                    if not self.can_access_submission(session, user_id, submission_id):
                        raise Forbidden("Forbidden")
                return view(*args, **kwargs)

            return wrapper

        return decorator

    def require_reviewer(
        self,
        conference_id_param: str = "conference_id",
        paper_id_param: str = "paper_id",
    ):
        """Enforce needing Reviewer role on a route with conference_id and paper_id URL parameters."""

        def decorator(view):
            @wraps(view)
            def wrapper(*args, **kwargs):
                user_id = self._current_user_id()
                if not user_id:
                    raise Unauthorized("Unauthorized")
                conference_id = kwargs.get(conference_id_param)
                paper_id = kwargs.get(paper_id_param)
                if not conference_id or not paper_id:
                    raise Forbidden("Forbidden")
                with Session(get_engine()) as session:
                    if not self.can_access_review(session, user_id, conference_id, paper_id):
                        raise Forbidden("Forbidden")
                return view(*args, **kwargs)

            return wrapper

        return decorator


role_service = RoleService()

user_has_role = role_service.user_has_role
can_access_conference = role_service.can_access_conference
can_access_submission = role_service.can_access_submission
can_access_review = role_service.can_access_review
assign_role = role_service.assign_role
require_chair = role_service.require_chair
require_author = role_service.require_author
require_reviewer = role_service.require_reviewer
