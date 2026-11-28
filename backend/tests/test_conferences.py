from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from jwt import PyJWKClient
from sqlalchemy import select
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
    "realm_access": {"roles": ["chair"]},
    "azp": CLIENT_ID,
}
AUTHOR = {
    "sub": "author-1",
    "realm_access": {"roles": ["author"]},
    "azp": CLIENT_ID,
}
CLAIMS = {
    "chair-token": CHAIR,
    "author-token": AUTHOR,
    "incomplete-chair-token": {**CHAIR, "sub": "chair-2", "email": None},
}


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
            Role(id="chair", role="chair"),
            Role(id="author", role="author"),
            Role(id="reviewer", role="reviewer"),
        ])
    yield application
    engine.dispose()


def _client(app, token: str):
    client = app.test_client()
    client.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    return client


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

    summary = {field: created[field] for field in ("id", "name", "description", "submissionDeadline")}
    assert _client(app, "author-token").get(ENDPOINT).json == {
        "conferences": [summary], "canCreate": False,
    }


def test_anonymous_requests_are_rejected(app, details):
    client = app.test_client()

    assert client.get(ENDPOINT).status_code == 401
    assert client.post(ENDPOINT, json={**details, "userId": CHAIR["sub"]}).status_code == 401
    with Session(app.extensions["db_engine"]) as session:
        assert session.scalar(select(Conference)) is None
        assert session.scalar(select(User)) is None


def test_verified_non_chair_cannot_create(app, details):
    author = _client(app, "author-token")
    response = author.post(ENDPOINT, json={**details, "role": "chair"})
    assert response.status_code == 403
    assert author.get(ENDPOINT).json["conferences"] == []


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


def test_creating_conference_assigns_chair_role_in_db(app, chair_client, details):
    assert chair_client.post(ENDPOINT, json=details).status_code == 201
    assert chair_client.post(ENDPOINT, json={**details, "name": "Second Conference"}).status_code == 201

    with Session(app.extensions["db_engine"]) as session:
        roles = session.scalars(
            select(UserRole.role_id).where(UserRole.user_id == CHAIR["sub"])
        ).all()
    assert roles == ["chair"]
