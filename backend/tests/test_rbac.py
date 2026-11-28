from datetime import datetime, timezone

import pytest
from flask import g
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import create_app
from app.auth.rbac import (
    can_access_conference,
    can_access_review,
    can_access_submission,
    require_author,
    require_chair,
    require_reviewer,
    ROLE_AUTHOR, 
    ROLE_CHAIR, 
    ROLE_REVIEWER, 
    assign_role, 
    user_has_role
)
from app.db import Base, get_engine
from app.models.schema import Conference, Feedback, Paper, Role, Submission, User, UserRole


@pytest.fixture()
def app():
    test_app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": "sqlite:///:memory:",
        }
    )

    with test_app.app_context():
        engine = get_engine()
        Base.metadata.create_all(engine)

        now = datetime.now(timezone.utc)
        with Session(engine) as session:
            # Roles
            session.add_all(
                [
                    Role(id="chair", role="chair"),
                    Role(id="author", role="author"),
                    Role(id="reviewer", role="reviewer"),
                ]
            )

            # Users
            session.add_all(
                [
                    User(id="u-chair", firstname="C", lastname="One", email="c@test.local", created_at=now, updated_at=now),
                    User(id="u-author", firstname="A", lastname="One", email="a@test.local", created_at=now, updated_at=now),
                    User(id="u-reviewer", firstname="R", lastname="One", email="r@test.local", created_at=now, updated_at=now),
                    User(id="u-multi", firstname="M", lastname="One", email="m@test.local", created_at=now, updated_at=now),
                    User(id="u-norole", firstname="N", lastname="One", email="n@test.local", created_at=now, updated_at=now),
                ]
            )

            # Role assignments (u-multi has both chair and author)
            session.add_all(
                [
                    UserRole(id="ur-1", user_id="u-chair", role_id="chair"),
                    UserRole(id="ur-2", user_id="u-author", role_id="author"),
                    UserRole(id="ur-3", user_id="u-reviewer", role_id="reviewer"),
                    UserRole(id="ur-4", user_id="u-multi", role_id="chair"),
                    UserRole(id="ur-5", user_id="u-multi", role_id="author"),
                ]
            )

            # Conferences
            session.add_all(
                [
                    Conference(id="conf-1", user_id="u-chair", deadline=now, title="Conf 1", description="D1", created_at=now, updated_at=now),
                    Conference(id="conf-2", user_id="u-norole", deadline=now, title="Conf 2", description="D2", created_at=now, updated_at=now),
                ]
            )

            # Paper & Submission (paper-1 submitted to conf-1 by u-author)
            session.add(
                Paper(id="paper-1", user_id="u-author", pdf="/data/papers/p1.pdf", title="P1", abstract="Abs", authors="A One", created_at=now, updated_at=now)
            )
            session.add(
                Submission(id="sub-1", user_id="u-author", paper_id="paper-1", conference_id="conf-1", created_at=now, updated_at=now)
            )

            # Feedback assignment (u-reviewer assigned to paper-1)
            session.add(
                Feedback(id="fb-1", user_id="u-reviewer", paper_id="paper-1", score=None, commentary=None, created_at=now, updated_at=now)
            )
            session.commit()

    # Register minimal test routes to verify decorator HTTP status codes
    @test_app.get("/test/conferences/<conference_id>")
    @require_chair()
    def test_chair_route(conference_id):
        return {"ok": True}, 200

    @test_app.get("/test/submissions/<submission_id>")
    @require_author()
    def test_author_route(submission_id):
        return {"ok": True}, 200

    @test_app.get("/test/conferences/<conference_id>/papers/<paper_id>/review")
    @require_reviewer()
    def test_reviewer_route(conference_id, paper_id):
        return {"ok": True}, 200

    @test_app.before_request
    def inject_test_claims():
        from flask import request
        sub = request.headers.get("X-Test-Sub")
        if sub:
            g.claims = {"sub": sub}

    return test_app


# --- Pure Policy Tests ---

def test_chair_access(app):
    with app.app_context(), Session(get_engine()) as session:
        assert can_access_conference(session, "u-chair", "conf-1") is True
        # Owns conf-2 but lacks chair role
        assert can_access_conference(session, "u-norole", "conf-2") is False
        # Has chair role (via multi-role) but does not own conf-1
        assert can_access_conference(session, "u-multi", "conf-1") is False


def test_author_access(app):
    with app.app_context(), Session(get_engine()) as session:
        assert can_access_submission(session, "u-author", "sub-1") is True
        # Has author role but does not own sub-1
        assert can_access_submission(session, "u-multi", "sub-1") is False
        # Chair cannot access author submission details via author rule
        assert can_access_submission(session, "u-chair", "sub-1") is False


def test_reviewer_access(app):
    with app.app_context(), Session(get_engine()) as session:
        assert can_access_review(session, "u-reviewer", "conf-1", "paper-1") is True
        # Wrong conference for paper-1
        assert can_access_review(session, "u-reviewer", "conf-2", "paper-1") is False
        # Wrong user
        assert can_access_review(session, "u-author", "conf-1", "paper-1") is False

# --- Assign_role() Tests ---

def test_assign_role_grants_new_role(app):
    with app.app_context(), Session(get_engine()) as session:
        assert user_has_role(session, "u-norole", ROLE_CHAIR) is False

        assign_role(session, "u-norole", ROLE_CHAIR)
        session.commit()

        assert user_has_role(session, "u-norole", ROLE_CHAIR) is True


def test_assign_role_is_idempotent(app):
    """Calling assign_role twice for the same user+role must not raise IntegrityError or duplicate rows."""
    with app.app_context(), Session(get_engine()) as session:
        assign_role(session, "u-chair", ROLE_CHAIR)
        assign_role(session, "u-chair", ROLE_CHAIR)
        session.commit()

        count = session.scalar(
            select(func.count(UserRole.id)).where(
                UserRole.user_id == "u-chair",
                UserRole.role_id == ROLE_CHAIR,
            )
        )
        assert count == 1


def test_assign_role_supports_multiple_roles_per_user(app):
    with app.app_context(), Session(get_engine()) as session:
        assign_role(session, "u-author", ROLE_REVIEWER)
        session.commit()

        assert user_has_role(session, "u-author", ROLE_AUTHOR) is True
        assert user_has_role(session, "u-author", ROLE_REVIEWER) is True


def test_assign_role_respects_caller_rollback(app):
    """assign_role must not commit on its own so failed route transactions roll back cleanly."""
    with app.app_context(), Session(get_engine()) as session:
        assign_role(session, "u-norole", ROLE_REVIEWER)
        session.rollback()

    with app.app_context(), Session(get_engine()) as session:
        assert user_has_role(session, "u-norole", ROLE_REVIEWER) is False


# --- Decorator HTTP Tests ---

def test_decorators_return_expected_status_codes(app):
    client = app.test_client()

    # Unauthenticated -> 401
    assert client.get("/test/conferences/conf-1").status_code == 401

    # Chair
    assert client.get("/test/conferences/conf-1", headers={"X-Test-Sub": "u-chair"}).status_code == 200
    assert client.get("/test/conferences/conf-1", headers={"X-Test-Sub": "u-multi"}).status_code == 403

    # Author
    assert client.get("/test/submissions/sub-1", headers={"X-Test-Sub": "u-author"}).status_code == 200
    assert client.get("/test/submissions/sub-1", headers={"X-Test-Sub": "u-chair"}).status_code == 403

    # Reviewer
    assert client.get("/test/conferences/conf-1/papers/paper-1/review", headers={"X-Test-Sub": "u-reviewer"}).status_code == 200
    assert client.get("/test/conferences/conf-2/papers/paper-1/review", headers={"X-Test-Sub": "u-reviewer"}).status_code == 403
