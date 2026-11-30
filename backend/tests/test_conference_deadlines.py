from datetime import UTC, datetime

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Conference, ConferenceDeadlineAudit
from test_conference_submissions import app as app, signed_in_client

URL = "/api/conferences/conference-1/deadlines"
SUBMISSION = "2026-11-16T12:00:00Z"
REVIEW = "2026-11-20T12:00:00Z"


@pytest.fixture
def deadlines_app(app):
    with Session(app.extensions["db_engine"]) as session, session.begin():
        conference = session.get(Conference, "conference-1")
        assert conference is not None
        conference.review_deadline = datetime.fromisoformat(REVIEW).replace(tzinfo=None)
    return app


def test_chair_updates_deadlines_and_logs_one_event(deadlines_app):
    chair = signed_in_client(deadlines_app, "chair-1", "chair")
    before, = chair.get("/api/conferences").json["conferences"]
    assert before["reviewDeadline"] == REVIEW
    changes = {
        "submissionDeadline": "2026-11-17T09:30:00+01:00",
        "reviewDeadline": "2026-11-22T17:00:00+01:00",
    }

    response = chair.patch(URL, json=changes)
    assert response.status_code == 200
    saved = response.json["conference"]
    assert saved["submissionDeadline"] == "2026-11-17T08:30:00Z"
    assert saved["reviewDeadline"] == "2026-11-22T16:00:00Z"
    assert chair.get("/api/conferences").json["conferences"] == [saved]
    author = signed_in_client(deadlines_app, "author", "author")
    catalog = {row["id"]: row for row in author.get("/api/conferences?view=submission").json["conferences"]}
    assert catalog["conference-1"]["submissionDeadline"] == saved["submissionDeadline"]
    assert "reviewDeadline" not in catalog["conference-1"]

    assert chair.patch(URL, json=changes).status_code == 200
    with Session(deadlines_app.extensions["db_engine"]) as session:
        audit, = session.execute(text(
            "SELECT conference_id, actor_id, action, created_at FROM conference_deadline_audit"
        ))
        assert (audit.conference_id, audit.actor_id, audit.action) == (
            "conference-1", "chair-1", "deadlines_updated",
        )
        assert audit.created_at is not None


def test_chair_can_edit_just_the_review_deadline_after_submissions_close(deadlines_app, monkeypatch):
    class RequestTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 18, 12, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr("app.routes.conferences.datetime", RequestTime)
    chair = signed_in_client(deadlines_app, "chair-1", "chair")
    response = chair.patch(URL, json={"reviewDeadline": "2026-11-27T12:00:00Z"})
    assert response.status_code == 200
    assert response.json["conference"]["submissionDeadline"] == SUBMISSION
    assert response.json["conference"]["reviewDeadline"] == "2026-11-27T12:00:00Z"


def test_chair_can_edit_just_the_submission_deadline(deadlines_app):
    chair = signed_in_client(deadlines_app, "chair-1", "chair")
    response = chair.patch(URL, json={"submissionDeadline": "2026-11-19T15:00:00+01:00"})
    assert response.status_code == 200
    assert response.json["conference"]["submissionDeadline"] == "2026-11-19T14:00:00Z"
    assert response.json["conference"]["reviewDeadline"] == REVIEW


def test_chair_can_set_missing_legacy_review_deadline(app):
    chair = signed_in_client(app, "chair-1", "chair")
    assert chair.get("/api/conferences").json["conferences"][0]["reviewDeadline"] is None
    response = chair.patch(URL, json={"reviewDeadline": REVIEW})
    assert response.status_code == 200
    assert response.json["conference"]["reviewDeadline"] == REVIEW


def test_app_has_a_default_request_body_limit(app):
    assert app.config["MAX_CONTENT_LENGTH"] == 12 * 1024 * 1024


@pytest.mark.parametrize(("size", "app_limit", "expected_status"), [
    (4096, None, 200),
    (4097, None, 413),
    (129, 128, 413),
])
def test_deadline_request_body_limit(deadlines_app, size, app_limit, expected_status):
    deadlines_app.config["MAX_CONTENT_LENGTH"] = app_limit
    chair = signed_in_client(deadlines_app, "chair-1", "chair")
    body = '{"reviewDeadline":"2026-11-27T12:00:00Z"}'.ljust(size)

    response = chair.patch(URL, data=body, content_type="application/json")

    assert response.status_code == expected_status
    if expected_status == 413:
        assert response.json["referenceId"]
        conference, = chair.get("/api/conferences").json["conferences"]
        assert conference["reviewDeadline"] == REVIEW


@pytest.mark.parametrize(("subject", "role", "status"), [
    (None, None, 401), ("chair-1", "author", 403), ("chair-2", "chair", 403),
])
def test_only_owning_chair_can_edit_deadlines(deadlines_app, subject, role, status):
    app = deadlines_app
    client = app.test_client() if subject is None else signed_in_client(app, subject, role)
    response = client.patch(URL, json={"reviewDeadline": "2026-11-27T12:00:00Z"})
    assert response.status_code == status
    assert response.json["referenceId"]
    with Session(app.extensions["db_engine"]) as session:
        conference = session.get(Conference, "conference-1")
        assert conference is not None
        assert conference.review_deadline == datetime(2026, 11, 20, 12)


@pytest.mark.parametrize(("field", "value"), [
    ("reviewDeadline", "bad date"),
    ("reviewDeadline", "2026-11-27T12:00:00"),
    ("reviewDeadline", "2026-11-16T13:00:00+01:00"),
    ("reviewDeadline", "2026-11-16T11:59:00Z"),
    ("submissionDeadline", None),
])
def test_invalid_deadlines_return_field_errors(deadlines_app, field, value):
    chair = signed_in_client(deadlines_app, "chair-1", "chair")
    response = chair.patch(URL, json={field: value})
    assert response.status_code == 400
    assert field in response.json["fields"]
    before, = chair.get("/api/conferences").json["conferences"]
    assert before["submissionDeadline"] == SUBMISSION
    assert before["reviewDeadline"] == REVIEW


def test_audit_write_failure_rolls_back_deadlines(deadlines_app, caplog):
    chair = signed_in_client(deadlines_app, "chair-1", "chair")

    def fail_audit_insert(mapper, connection, audit):
        raise SQLAlchemyError("confidential database detail")

    event.listen(ConferenceDeadlineAudit, "before_insert", fail_audit_insert)
    try:
        response = chair.patch(URL, json={
            "submissionDeadline": "2026-11-17T12:00:00Z",
            "reviewDeadline": "2026-11-27T12:00:00Z",
        })
    finally:
        event.remove(ConferenceDeadlineAudit, "before_insert", fail_audit_insert)

    assert response.status_code == 503
    assert response.json["referenceId"] in caplog.text
    assert "confidential" not in caplog.text
    assert "confidential" not in response.get_data(as_text=True)
    before, = chair.get("/api/conferences").json["conferences"]
    assert before["submissionDeadline"] == SUBMISSION
    assert before["reviewDeadline"] == REVIEW
    with Session(deadlines_app.extensions["db_engine"]) as session:
        assert session.scalar(select(ConferenceDeadlineAudit)) is None
