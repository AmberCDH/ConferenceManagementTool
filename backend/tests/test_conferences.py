from datetime import UTC, datetime, timedelta, timezone

import pytest
from flask import g
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import create_app
from app.db import Base
from app.models import Conference, User
from app.routes import conferences

ENDPOINT = "/api/conferences"
CHAIR = {
    "sub": "chair-1",
    "given_name": "Test",
    "family_name": "Chair",
    "email": "chair@example.test",
    "realm_access": {"roles": ["chair"]},
}
AUTHOR = {"sub": "author-1", "realm_access": {"roles": ["author"]}}


@pytest.fixture
def app():
    app = create_app({"TESTING": True, "DATABASE_URL": "sqlite://"})
    engine = app.extensions["db_engine"]
    Base.metadata.create_all(engine)

    @app.before_request
    def set_verified_claims():
        g.claims = app.config.get("TEST_CLAIMS")

    yield app
    engine.dispose()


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


def test_conference_uses_verified_chair_and_is_discoverable_by_author(app, details):
    client = app.test_client()
    app.config["TEST_CLAIMS"] = CHAIR
    assert client.get(ENDPOINT).json == {"conferences": [], "canCreate": True}
    response = client.post(ENDPOINT, json={**details, "userId": AUTHOR["sub"]})
    assert response.status_code == 201
    created = response.json["conference"]
    assert created["name"] == "Computing Conference"
    assert created["description"] == "Annual research conference"
    for field in ("submissionDeadline", "reviewDeadline"):
        assert created[field].endswith("Z")
        assert datetime.fromisoformat(created[field]) == datetime.fromisoformat(details[field])

    with Session(app.extensions["db_engine"]) as session:
        conference = session.get(Conference, created["id"])
        assert conference.user_id == CHAIR["sub"]
        assert conference.review_deadline.replace(tzinfo=UTC) == datetime.fromisoformat(created["reviewDeadline"])
        assert session.get(User, CHAIR["sub"]).email == CHAIR["email"]
        assert session.get(User, AUTHOR["sub"]) is None

    app.config["TEST_CLAIMS"] = AUTHOR
    summary = {field: created[field] for field in ("id", "name", "description", "submissionDeadline")}
    assert client.get(ENDPOINT).json == {"conferences": [summary], "canCreate": False}


def test_anonymous_creation_stores_no_owner(app, details):
    client = app.test_client()
    assert client.get(ENDPOINT).json == {"conferences": [], "canCreate": True}
    response = client.post(ENDPOINT, json={**details, "userId": CHAIR["sub"]})

    assert response.status_code == 201
    created = response.json["conference"]
    assert client.get(ENDPOINT).json["conferences"][0]["id"] == created["id"]
    with Session(app.extensions["db_engine"]) as session:
        assert session.get(Conference, created["id"]).user_id is None
        assert session.scalar(select(User)) is None


def test_verified_non_chair_cannot_create(app, details):
    client = app.test_client()
    app.config["TEST_CLAIMS"] = AUTHOR
    response = client.post(ENDPOINT, json={**details, "role": "chair"})
    assert response.status_code == 403
    assert client.get(ENDPOINT).json["conferences"] == []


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
def test_invalid_fields_leave_database_untouched(app, details, field, value):
    details[field] = value
    response = app.test_client().post(ENDPOINT, json=details)

    assert response.status_code == 400
    assert field in response.json["fields"]
    with Session(app.extensions["db_engine"]) as session:
        assert session.scalar(select(Conference)) is None
        assert session.scalar(select(User)) is None


@pytest.mark.parametrize("difference", [timedelta(0), -timedelta(hours=1)])
def test_review_deadline_must_be_strictly_later(app, details, difference):
    submission = datetime.fromisoformat(details["submissionDeadline"])
    details["reviewDeadline"] = (submission.astimezone(UTC) + difference).isoformat()
    client = app.test_client()

    response = client.post(ENDPOINT, json=details)

    assert response.status_code == 400
    assert response.json["fields"]["reviewDeadline"] == (
        "The review deadline must be later than the submission deadline."
    )
    assert client.get(ENDPOINT).json["conferences"] == []


def test_deadline_is_still_checked_when_the_post_arrives(app, details, monkeypatch):
    class RequestTime(datetime):
        @classmethod
        def now(cls, tz):
            return datetime(2028, 2, 9, 13, 32, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(conferences, "datetime", RequestTime)
    details["submissionDeadline"] = "2028-02-09T14:30:00+01:00"
    details["reviewDeadline"] = "2028-02-09T15:00:00+01:00"
    client = app.test_client()

    response = client.post(ENDPOINT, json=details)

    assert response.status_code == 400
    assert response.json["fields"] == {"submissionDeadline": "The deadline must be in the future."}
    assert client.get(ENDPOINT).json["conferences"] == []


def test_incomplete_chair_profile_does_not_create_conference(app, details):
    app.config["TEST_CLAIMS"] = {**CHAIR, "email": None}
    client = app.test_client()

    assert client.post(ENDPOINT, json=details).status_code == 422
    assert client.get(ENDPOINT).json["conferences"] == []
