from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from jwt import PyJWKClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import auth, create_app
from app.db import Base
from app.models import Conference, Role, User, UserRole

ENDPOINT = "/api/conferences"
ISSUER = "http://localhost:8080/realms/cmt"
JWKS_URL = "http://keycloak:8080/realms/cmt/protocol/openid-connect/certs"
CLIENT_ID = "frontend"
CHAIR = {
    "sub": "chair-1",
    "given_name": "Test",
    "family_name": "Chair",
    "email": "chair@example.test",
    "azp": CLIENT_ID,
}
OTHER_CHAIR = {**CHAIR, "sub": "chair-3", "email": "chair3@example.test"}
NEWCOMER = {
    **CHAIR, "sub": "newcomer-1", "given_name": "New", "family_name": "Comer",
    "email": "newcomer@example.test",
}
TOKEN_ONLY_CHAIR = {
    **CHAIR, "sub": "chair-9", "email": "chair9@example.test",
    "realm_access": {"roles": ["chair"]},
}
AUTHOR = {"sub": "author-1", "azp": CLIENT_ID}
CLAIMS = {
    "chair-token": CHAIR,
    "other-chair-token": OTHER_CHAIR,
    "newcomer-token": NEWCOMER,
    "token-only-chair-token": TOKEN_ONLY_CHAIR,
    "author-token": AUTHOR,
    "incomplete-chair-token": {**CHAIR, "sub": "chair-2", "email": None},
}
CHAIR_ROLE_ID = "role-chair"


@pytest.fixture
def app(monkeypatch):
    auth._jwks_client.cache_clear()
    monkeypatch.setattr(
        PyJWKClient,
        "get_signing_key_from_jwt",
        lambda self, token: SimpleNamespace(key="test-key"),
    )
    monkeypatch.setattr(
        auth.jwt,
        "decode",
        lambda token, key, **kwargs: CLAIMS.get(token, {}),
    )
    application = create_app({
        "TESTING": True,
        "DATABASE_URL": "sqlite://",
        "KEYCLOAK_ISSUER": ISSUER,
        "KEYCLOAK_JWKS_URL": JWKS_URL,
        "KEYCLOAK_CLIENT_ID": CLIENT_ID,
    })
    engine = application.extensions["db_engine"]
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        session.add_all([
            Role(id=CHAIR_ROLE_ID, role="chair"),
            Role(id="role-author", role="author"),
            Role(id="role-reviewer", role="reviewer"),
        ])
    yield application
    engine.dispose()


def _client(app, token: str):
    client = app.test_client()
    client.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    return client


def _role_ids(app, user_id: str) -> list[str]:
    with Session(app.extensions["db_engine"]) as session:
        return session.scalars(select(UserRole.role_id).where(UserRole.user_id == user_id)).all()


@pytest.fixture
def chair_client(app):
    return _client(app, "chair-token")


@pytest.fixture
def details():
    now = datetime.now(UTC).replace(microsecond=0)
    offset = timezone(timedelta(hours=1))
    return {
        "name": "  Computing Conference  ",
        "description": "  Annual research conference  ",
        "submissionDeadline": (now + timedelta(days=2)).astimezone(offset).isoformat(),
        "reviewDeadline": (now + timedelta(days=3)).astimezone(offset).isoformat(),
    }


def test_conference_uses_verified_chair_and_is_discoverable_by_author(app, chair_client, details):
    assert chair_client.get(ENDPOINT).json == {"conferences": [], "canCreate": True}
    response = chair_client.post(ENDPOINT, json={**details, "userId": AUTHOR["sub"]})
    assert response.status_code == 201
    created = response.json["conference"]
    assert created["name"] == "Computing Conference"
    assert created["description"] == "Annual research conference"
    for field in ("submissionDeadline", "reviewDeadline"):
        assert created[field].endswith("Z")
        assert datetime.fromisoformat(created[field]) == datetime.fromisoformat(details[field])

    with Session(app.extensions["db_engine"]) as session:
        conference = session.get(Conference, created["id"])
        assert conference is not None
        assert conference.user_id == CHAIR["sub"]
        assert conference.review_deadline is not None
        assert conference.review_deadline.replace(tzinfo=UTC) == datetime.fromisoformat(created["reviewDeadline"])
        chair = session.get(User, CHAIR["sub"])
        assert chair is not None
        assert chair.email == CHAIR["email"]
        assert session.get(User, AUTHOR["sub"]) is None

    # The owner, now a chair in the database, gets the owner-only fields.
    assert chair_client.get(ENDPOINT).json == {"conferences": [created], "canCreate": True}

    # Anyone else sees the public summary only. Every logged-in user may create a conference.
    summary = {field: created[field] for field in ("id", "name", "description", "submissionDeadline")}
    assert _client(app, "author-token").get(ENDPOINT).json == {
        "conferences": [summary], "canCreate": True,
    }


def test_anonymous_requests_are_rejected(app, details):
    client = app.test_client()

    assert client.get(ENDPOINT).status_code == 401
    assert client.post(ENDPOINT, json={**details, "userId": CHAIR["sub"]}).status_code == 401
    with Session(app.extensions["db_engine"]) as session:
        assert session.scalar(select(Conference)) is None
        assert session.scalar(select(User)) is None


def test_any_verified_user_can_create_and_becomes_chair(app, details):
    newcomer = _client(app, "newcomer-token")
    assert _role_ids(app, NEWCOMER["sub"]) == []

    # A "role" field in the request body must not grant anything.
    response = newcomer.post(ENDPOINT, json={**details, "role": "reviewer"})

    assert response.status_code == 201
    assert _role_ids(app, NEWCOMER["sub"]) == [CHAIR_ROLE_ID]
    listed = newcomer.get(ENDPOINT).json["conferences"]
    assert [conference["id"] for conference in listed] == [response.json["conference"]["id"]]
    assert listed[0]["canViewSubmissions"] is True


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", None),
        ("name", " \n\t"),
        ("name", "n" * 256),
        ("description", None),
        ("description", " \n\t"),
        ("submissionDeadline", None),
        ("reviewDeadline", " "),
        ("submissionDeadline", "2026-01-01T12:00:00Z"),
        ("reviewDeadline", "2026-01-01T12:00:00Z"),
        ("submissionDeadline", "2999-01-01T12:00:00"),
        ("reviewDeadline", "not a date"),
    ],
)
def test_invalid_fields_leave_database_untouched(app, chair_client, details, field, value):
    details[field] = value
    response = chair_client.post(ENDPOINT, json=details)

    assert response.status_code == 400
    assert field in response.json["fields"]
    with Session(app.extensions["db_engine"]) as session:
        assert session.scalar(select(Conference)) is None
        assert session.scalar(select(User)) is None
    assert _role_ids(app, CHAIR["sub"]) == []


@pytest.mark.parametrize("difference", [timedelta(0), -timedelta(hours=1)])
def test_review_deadline_must_be_strictly_later(app, chair_client, details, difference):
    submission = datetime.fromisoformat(details["submissionDeadline"])
    details["reviewDeadline"] = (submission.astimezone(UTC) + difference).isoformat()

    response = chair_client.post(ENDPOINT, json=details)

    assert response.status_code == 400
    assert response.json["fields"]["reviewDeadline"] == (
        "The review deadline must be later than the submission deadline."
    )
    assert chair_client.get(ENDPOINT).json["conferences"] == []


def test_deadline_is_still_checked_when_the_post_arrives(app, chair_client, details, monkeypatch):
    class RequestTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2028, 2, 9, 13, 32, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr("app.routes.conferences.datetime", RequestTime)
    details["submissionDeadline"] = "2028-02-09T14:30:00+01:00"
    details["reviewDeadline"] = "2028-02-09T15:00:00+01:00"

    response = chair_client.post(ENDPOINT, json=details)

    assert response.status_code == 400
    assert response.json["fields"] == {"submissionDeadline": "The deadline must be in the future."}
    assert chair_client.get(ENDPOINT).json["conferences"] == []


def test_incomplete_chair_profile_does_not_create_conference(app, details):
    chair = _client(app, "incomplete-chair-token")

    assert chair.post(ENDPOINT, json=details).status_code == 422
    assert chair.get(ENDPOINT).json["conferences"] == []
    assert _role_ids(app, "chair-2") == []


def test_creating_conference_assigns_chair_role_in_db(app, chair_client, details):
    assert chair_client.post(ENDPOINT, json=details).status_code == 201
    assert chair_client.post(ENDPOINT, json={**details, "name": "Second Conference"}).status_code == 201

    # The id of the "chair" role, granted exactly once however many conferences exist.
    assert _role_ids(app, CHAIR["sub"]) == [CHAIR_ROLE_ID]


def test_chair_sees_own_conferences_and_everyone_else_sees_all(app, chair_client, details):
    other = _client(app, "other-chair-token")
    mine = chair_client.post(ENDPOINT, json={**details, "name": "Mine"}).json["conference"]
    theirs = other.post(ENDPOINT, json={**details, "name": "Theirs"}).json["conference"]

    # Normal view: a chair sees only conferences they own, with the owner-only fields.
    own = chair_client.get(ENDPOINT).json["conferences"]
    assert [conference["id"] for conference in own] == [mine["id"]]
    assert own[0]["canViewSubmissions"] is True

    # Submission view: every conference, without owner-only fields, and nothing to create.
    response = chair_client.get(f"{ENDPOINT}?view=submission")
    assert response.json["canCreate"] is False
    assert {conference["id"] for conference in response.json["conferences"]} == {mine["id"], theirs["id"]}
    assert all("canViewSubmissions" not in conference for conference in response.json["conferences"])

    # A user who owns nothing sees every conference, again without owner-only fields.
    everything = _client(app, "author-token").get(ENDPOINT).json["conferences"]
    assert {conference["id"] for conference in everything} == {mine["id"], theirs["id"]}
    assert all("canViewSubmissions" not in conference for conference in everything)


def test_chair_role_in_token_alone_is_ignored(app, chair_client, details):
    chair_client.post(ENDPOINT, json=details)

    listing = _client(app, "token-only-chair-token").get(ENDPOINT).json

    assert len(listing["conferences"]) == 1  # not filtered like a real chair's list
    assert "canViewSubmissions" not in listing["conferences"][0]
    assert _role_ids(app, TOKEN_ONLY_CHAIR["sub"]) == []


def test_chair_routes_require_chair_role_and_ownership(app, chair_client, details):
    conference_id = chair_client.post(ENDPOINT, json=details).json["conference"]["id"]
    # A second chair: has the role (by creating a conference) but does not own this one.
    _client(app, "other-chair-token").post(ENDPOINT, json={**details, "name": "Theirs"})
    new_review_deadline = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    deadlines = f"{ENDPOINT}/{conference_id}/deadlines"
    submissions = f"{ENDPOINT}/{conference_id}/submissions"

    for token in ("other-chair-token", "token-only-chair-token", "author-token"):
        client = _client(app, token)
        assert client.patch(deadlines, json={"reviewDeadline": new_review_deadline}).status_code == 403
        assert client.get(submissions).status_code == 403

    assert chair_client.get(submissions).status_code == 200
    assert chair_client.patch(deadlines, json={"reviewDeadline": new_review_deadline}).status_code == 200


def test_missing_chair_role_row_fails_cleanly(app, chair_client, details):
    with Session(app.extensions["db_engine"]) as session, session.begin():
        session.execute(delete(Role).where(Role.role == "chair"))

    response = chair_client.post(ENDPOINT, json=details)

    assert response.status_code == 503
    with Session(app.extensions["db_engine"]) as session:
        assert session.scalar(select(Conference)) is None
        assert session.scalar(select(User)) is None


def test_conference_is_not_saved_if_granting_the_role_fails(app, chair_client, details, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("role assignment failed")

    monkeypatch.setattr("app.routes.conferences.role_service.assign_role", fail)

    try:
        response = chair_client.post(ENDPOINT, json=details)
    except RuntimeError:
        pass 
    else:
        assert response.status_code >= 500

    with Session(app.extensions["db_engine"]) as session:
        assert session.scalar(select(Conference)) is None
        assert session.scalar(select(User)) is None
    assert _role_ids(app, CHAIR["sub"]) == []