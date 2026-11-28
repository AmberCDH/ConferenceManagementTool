from datetime import datetime
from types import SimpleNamespace

import pytest
from jwt import PyJWKClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app import auth, create_app
from app.db import Base
from app.models import Conference, Paper, Role, Submission, User, UserRole


@pytest.fixture
def app(monkeypatch):
    verified_tokens = {}
    auth._jwks_client.cache_clear()
    monkeypatch.setattr(
        PyJWKClient,
        "get_signing_key_from_jwt",
        lambda self, token: SimpleNamespace(key="test-key"),
    )
    monkeypatch.setattr(auth.jwt, "decode", lambda token, key, **kwargs: verified_tokens.get(token, {}))
    app = create_app({
        "TESTING": True,
        "DATABASE_URL": "sqlite://",
        "KEYCLOAK_ISSUER": "http://localhost:8080/realms/cmt",
        "KEYCLOAK_JWKS_URL": "http://keycloak:8080/realms/cmt/protocol/openid-connect/certs",
        "KEYCLOAK_CLIENT_ID": "frontend",
    })
    app.config["TEST_VERIFIED_TOKENS"] = verified_tokens
    engine = app.extensions["db_engine"]
    Base.metadata.create_all(engine)
    now = datetime(2026, 11, 16, 12)
    timestamps = {"created_at": now, "updated_at": now}

    with Session(engine) as session, session.begin():
        for role_name in ("chair", "author", "reviewer"):
            session.add(Role(id=role_name, role=role_name))
        for user_id, name in (("chair-1", "First"), ("chair-2", "Second")):
            session.add(User(
                id=user_id, firstname=name, lastname="Chair",
                email=f"{user_id}@example.test", **timestamps,
            ))
        session.flush()
        for conference_id, owner in (
            ("conference-1", "chair-1"), ("conference-2", "chair-2"), ("guest-conference", None),
        ):
            session.add(Conference(
                id=conference_id, user_id=owner, title=conference_id,
                description="Test conference", deadline=now, **timestamps,
            ))

    yield app
    engine.dispose()


def signed_in_client(app, subject, role):
    token = f"{subject}-{role}-token"
    app.config["TEST_VERIFIED_TOKENS"][token] = {
        "sub": subject, "realm_access": {"roles": [role]}, "azp": "frontend",
    }
    with Session(app.extensions["db_engine"]) as session, session.begin():
        if session.get(User, subject) is not None:
            session.execute(delete(UserRole).where(UserRole.user_id == subject))
            if session.get(Role, role) is not None:
                session.add(UserRole(id=f"{subject}-{role}", user_id=subject, role_id=role))
    client = app.test_client()
    client.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    return client


def submissions(client, conference_id, **kwargs):
    return client.get(f"/api/conferences/{conference_id}/submissions", **kwargs)


def test_submissions_require_a_verified_login(app):
    response = submissions(
        app.test_client(), "conference-1",
        headers={"Authorization": "Bearer forged", "X-User-Id": "chair-1", "X-Role": "chair"},
    )
    assert response.status_code == 401


def test_owning_a_conference_without_the_chair_role_does_not_grant_access(app):
    client = signed_in_client(app, "chair-1", "author")
    assert submissions(client, "conference-1").status_code == 403


@pytest.mark.parametrize("conference_id", ["conference-2", "guest-conference", "unknown"])
def test_chair_cannot_open_unowned_conference_submissions(app, conference_id):
    client = signed_in_client(app, "chair-1", "chair")
    response = submissions(client, conference_id)
    assert response.status_code == 403
    assert "submissions" not in response.json


def test_chair_can_open_their_empty_conference(app):
    client = signed_in_client(app, "chair-1", "chair")
    response = submissions(client, "conference-1")
    assert response.status_code == 200
    assert response.json == {
        "conference": {"id": "conference-1", "name": "conference-1"},
        "submissions": [],
    }


def test_chair_sees_only_submissions_linked_to_the_selected_conference(app):
    now = datetime(2026, 11, 16, 12)
    timestamps = {"created_at": now, "updated_at": now}
    with Session(app.extensions["db_engine"]) as session, session.begin():
        session.add(User(
            id="author", firstname="Ada", lastname="Author", email="ada@example.test", **timestamps,
        ))
        session.flush()
        for paper_id, title in (("paper-1", "First paper"), ("paper-2", "Second paper")):
            session.add(Paper(
                id=paper_id, user_id="author", pdf="test.pdf", title=title, abstract="Test",
                authors="Ada Author", metadata_version=paper_id, **timestamps,
            ))
        session.flush()
        session.add_all([
            Submission(id="own-1", user_id="author", paper_id="paper-1",
                       conference_id="conference-1", **timestamps),
            Submission(id="own-2", user_id="chair-1", paper_id="paper-2",
                       conference_id="conference-1", status="accepted", **timestamps),
            Submission(id="other", user_id="author", paper_id="paper-2",
                       conference_id="conference-2", status="rejected", **timestamps),
            Submission(id="unlinked", user_id="author", paper_id="paper-1", **timestamps),
        ])

    client = signed_in_client(app, "chair-1", "chair")
    response = submissions(client, "conference-1")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"
    assert response.json["submissions"] == [
        {"id": "own-1", "paperTitle": "First paper", "paperVersion": "paper-1", "authorName": "Ada Author", "status": "pending"},
        {"id": "own-2", "paperTitle": "Second paper", "paperVersion": "paper-2", "authorName": "First Chair", "status": "accepted"},
    ]
    client = signed_in_client(app, "chair-2", "chair")
    assert submissions(client, "conference-2").json["submissions"] == [
        {"id": "other", "paperTitle": "Second paper", "paperVersion": "paper-2", "authorName": "Ada Author", "status": "rejected"},
    ]


def test_catalog_only_returns_owned_conferences_for_a_signed_in_chair(app):
    assert app.test_client().get("/api/conferences").status_code == 401
    for subject, role, expected in (
        ("chair-1", "author", []),
        ("chair-1", "chair", ["conference-1"]),
        ("chair-2", "chair", ["conference-2"]),
    ):
        client = signed_in_client(app, subject, role)
        response = client.get("/api/conferences")
        assert response.status_code == 200
        conferences = response.json["conferences"]
        if role == "chair":
            assert [item["id"] for item in conferences] == expected
        assert [
            item["id"] for item in conferences if item.get("canViewSubmissions")
        ] == expected


def test_author_picker_shows_conference_details_without_management_actions(app):
    client = signed_in_client(app, "chair-1", "chair")
    response = client.get("/api/conferences?view=submission")

    assert response.status_code == 200
    assert not response.json["canCreate"]
    conferences = response.json["conferences"]
    assert {item["id"] for item in conferences} == {"conference-1", "conference-2"}
    assert all("canViewSubmissions" not in item for item in conferences)
