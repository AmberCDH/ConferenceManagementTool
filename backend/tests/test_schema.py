"""PostgreSQL integration tests for the schema, migrations, and chair decisions."""

import os
from datetime import datetime

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, inspect, insert, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.models import (
    Conference,
    ConferenceDeadlineAudit,
    DecisionAudit,
    DecisionPaperRevision,
    Feedback,
    Paper,
    Role,
    Submission,
    User,
    UserRole,
)


@pytest.fixture(scope="module")
def schema_engine():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to the isolated PostgreSQL test database")
    parsed = make_url(url)
    if parsed.database != "cmt_schema_test" or parsed.username != "cmt_test":
        pytest.fail("Schema tests require the disposable cmt_schema_test database and cmt_test user")
    engine = create_engine(url)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", url)
        config = Config("alembic.ini")
        command.upgrade(config, "0001")
        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO users (first_name, last_name, email) "
                "VALUES ('Test', 'User', 'test@example.test')"
            ))
        with pytest.raises(DBAPIError, match="users contains records"):
            command.upgrade(config, "head")
        with engine.begin() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0001"
            assert connection.scalar(text("SELECT COUNT(*) FROM users")) == 1
            connection.execute(text("DELETE FROM users"))
        command.upgrade(config, "0005")
        with engine.begin() as connection:
            connection.execute(text(
                'INSERT INTO "Users" ("ID", firstname, lastname, email, "createdAt", "updatedAt") '
                "VALUES ('legacy-chair', 'Legacy', 'Chair', 'legacy@example.test', now(), now())"
            ))
            connection.execute(text(
                'INSERT INTO "Papers" ("ID", "userId", pdf, title, abstract, authors, desicion, "createdAt", "updatedAt") '
                "VALUES ('legacy-paper', 'legacy-chair', 'paper.pdf', 'Paper', 'Abstract', 'Legacy Chair', 'accepted', now(), now()), "
                "('unlinked-paper', 'legacy-chair', 'paper.pdf', 'Unlinked', 'Abstract', 'Legacy Chair', null, now(), now())"
            ))
            connection.execute(text(
                'INSERT INTO "Submission" ("ID", "userId", "paperId", "createdAt", "updatedAt") '
                "VALUES ('legacy-submission', 'legacy-chair', 'legacy-paper', now(), now()), "
                "('unlinked-submission', 'legacy-chair', 'unlinked-paper', now(), now())"
            ))
            connection.execute(text(
                'INSERT INTO "Conference" ("ID", "userId", "SubmissionId", deadline, title, description, '
                '"createdAt", "updatedAt") VALUES '
                "('legacy', 'legacy-chair', 'legacy-submission', '2026-12-01 12:00:00', "
                "'Legacy', 'Existing', now(), now())"
            ))
            connection.execute(text(
                'INSERT INTO "Conference" ("ID", "userId", "SubmissionId", deadline, title, description, '
                '"createdAt", "updatedAt") SELECT \'ambiguous\', "userId", "SubmissionId", deadline, '
                'title, description, "createdAt", "updatedAt" FROM "Conference" WHERE "ID" = \'legacy\''
            ))
        with pytest.raises(DBAPIError, match="legacy submission is linked to multiple conferences"):
            command.upgrade(config, "head")
        with engine.begin() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == (
                "0005"
            )
            connection.execute(text('DELETE FROM "Conference" WHERE "ID" = :id'), {"id": "ambiguous"})
        command.upgrade(config, "0007_conference_deadline_audit")
        with engine.begin() as connection:
            connection.execute(ConferenceDeadlineAudit.__table__.insert(), {
                "ID": "legacy-audit", "conference_id": "legacy", "actor_id": "legacy-chair",
                "action": "deadlines_updated", "created_at": datetime(2026, 11, 20, 12),
            })
        command.upgrade(config, "0006_private_decisions")
        with engine.begin() as connection:
            connection.execute(text(
                'INSERT INTO decision_audit ("ID", actor_id, submission_id, action, created_at) '
                "VALUES ('old-audit', 'legacy-chair', 'legacy-submission', 'accepted', now())"
            ))
        command.upgrade(config, "head")
        with engine.begin() as connection:
            assert connection.execute(text(
                'SELECT "ID", metadata_version FROM "Papers" ORDER BY "ID"'
            )).all() == [("legacy-paper", "legacy-paper"), ("unlinked-paper", "unlinked-paper")]
            assert connection.execute(text(
                "SELECT actor_id, action, paper_revision_id FROM decision_audit"
            )).one() == ("legacy-chair", "accepted", None)
            assert connection.execute(text(
                'SELECT deadline, "reviewDeadline" FROM "Conference" WHERE "ID" = :id'
            ), {"id": "legacy"}).one() == (datetime(2026, 12, 1, 12), None)
            assert connection.execute(text(
                'SELECT "ID", "conferenceId", status FROM "Submission" ORDER BY "ID"'
            )).all() == [
                ("legacy-submission", "legacy", "accepted"),
                ("unlinked-submission", None, "pending"),
            ]
            assert connection.scalar(text("SELECT COUNT(*) FROM conference_deadline_audit")) == 1
            connection.execute(text('DELETE FROM decision_audit'))
        with pytest.raises(DBAPIError, match="conference deadline audit records exist"):
            command.downgrade(config, "0006_submission_conference")
        with engine.begin() as connection:
            assert connection.scalar(text("SELECT COUNT(*) FROM conference_deadline_audit")) == 1
            connection.execute(text("DELETE FROM conference_deadline_audit WHERE \"ID\" = 'legacy-audit'"))
            connection.execute(text('DELETE FROM "Submission"'))
            connection.execute(text('DELETE FROM "Conference" WHERE "ID" = :id'), {"id": "legacy"})
            connection.execute(text('DELETE FROM "Papers"'))
            connection.execute(text('DELETE FROM "Users" WHERE "ID" = :id'), {"id": "legacy-chair"})
        command.downgrade(config, "0001")
        assert "users" in inspect(engine).get_table_names()
        command.upgrade(config, "head")
        command.check(config)
    yield engine
    engine.dispose()


def test_erd_table_and_column_names(schema_engine):
    expected = {
        "conference_deadline_audit": ["ID", "conference_id", "actor_id", "action", "created_at"],
        "decision_audit": ["ID", "actor_id", "submission_id", "action", "created_at", "paper_revision_id"],
        "decision_paper_revision": ["ID", "paper_version", "pdf", "title", "authors", "abstract", "summary", "conclusion"],
        "Users": ["ID", "firstname", "lastname", "email", "createdAt", "updatedAt"],
        "Roles": ["ID", "role"],
        "UsersRoles": ["ID", "userId", "roleId"],
        "Conference": ["ID", "userId", "deadline", "website", "title", "description",
                       "createdAt", "updatedAt", "reviewDeadline"],
        "Submission": ["ID", "userId", "paperId", "createdAt", "updatedAt", "conferenceId", "status", "decisionReleasedAt", "decision_revision_id"],
        "Papers": ["ID", "userId", "pdf", "title", "abstract", "summary", "conclusion", "desicion", "createdAt", "updatedAt", "authors", "metadata_version"],
        "Feedback": ["ID", "userId", "paperId", "score", "commentary", "createdAt", "updatedAt"],
    }
    schema = inspect(schema_engine)
    assert set(schema.get_table_names()) == {*expected, "alembic_version"}
    for table, columns in expected.items():
        assert [column["name"] for column in schema.get_columns(table)] == columns
        assert schema.get_pk_constraint(table)["constrained_columns"] == ["ID"]
    assert {constraint["name"] for constraint in schema.get_check_constraints("Conference")} == {
        "ck_conference_deadline_order",
    }
    columns = {column["name"]: column for column in schema.get_columns("Conference")}
    assert columns["userId"]["nullable"]

    papers = {column["name"]: column for column in schema.get_columns("Papers")}
    assert papers["authors"]["nullable"] is False


def test_erd_foreign_keys(schema_engine):
    expected = {
        "UsersRoles": {"userId": "Users", "roleId": "Roles"},
        "conference_deadline_audit": {"conference_id": "Conference", "actor_id": "Users"},
        "Conference": {"userId": "Users"},
        "Submission": {
            "userId": "Users", "paperId": "Papers", "conferenceId": "Conference",
            "decision_revision_id": "decision_paper_revision",
        },
        "decision_audit": {
            "actor_id": "Users", "submission_id": "Submission", "paper_revision_id": "decision_paper_revision",
        },
        "Papers": {"userId": "Users"},
        "Feedback": {"userId": "Users", "paperId": "Papers"},
    }
    schema = inspect(schema_engine)
    for table, references in expected.items():
        keys = schema.get_foreign_keys(table)
        assert {key["constrained_columns"][0]: key["referred_table"] for key in keys} == references
        assert all(key["referred_columns"] == ["ID"] for key in keys)
    assert ["conferenceId"] in [index["column_names"] for index in schema.get_indexes("Submission")]


def test_store_linked_erd_records(schema_engine):
    now = datetime(2026, 11, 11, 12)
    timestamps = {"createdAt": now, "updatedAt": now}
    with schema_engine.connect() as connection, connection.begin() as transaction:
        # Verify seeded roles from 0009_rbac_schema exist
        seeded_roles = set(connection.scalars(select(Role.role)).all())
        assert seeded_roles == {"chair", "author", "reviewer"}

        connection.execute(insert(User), {
            "ID": "user-1", "firstname": "Test", "lastname": "User", "email": "test@example.test", **timestamps,
        })
        connection.execute(insert(UserRole), {
            "ID": "ur-1", "userId": "user-1", "roleId": "chair",
        })
        connection.execute(insert(Paper), {
            "ID": "paper-1", "userId": "user-1", "pdf": "test.pdf", "title": "Test paper",
            "abstract": "Test abstract", "authors": "Test Author", "desicion": "accepted", **timestamps,
        })
        connection.execute(insert(Conference), {
            "ID": "conference-1", "userId": "user-1", "deadline": now,
            "website": "https://example.test", "title": "Test conference", "description": "Test", **timestamps,
        })
        connection.execute(insert(Submission), {
            "ID": "submission-1", "userId": "user-1", "paperId": "paper-1", "conferenceId": "conference-1",
            **timestamps,
        })
        connection.execute(insert(Feedback), {
            "ID": "feedback-1", "userId": "user-1", "paperId": "paper-1", "score": 4,
            "commentary": "Test feedback", **timestamps,
        })
        # Verify nullable draft feedback (reviewer assignment before review submission)
        connection.execute(insert(Feedback), {
            "ID": "feedback-2", "userId": "user-1", "paperId": "paper-1", "score": None,
            "commentary": None, **timestamps,
        })
        assert connection.execute(
            select(Paper.decision, Feedback.score)
            .join(Feedback)
            .where(Feedback.id == "feedback-1")
        ).one() == ("accepted", 4)
        transaction.rollback()


def test_us09_postgresql_decision_and_audit_are_atomic(schema_engine, monkeypatch):
    """Verify decision and audit writes roll back together on a foreign-key failure."""
    from types import SimpleNamespace

    from jwt import PyJWKClient
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from app import auth, create_app

    auth._jwks_client.cache_clear()
    monkeypatch.setattr(
        PyJWKClient, 'get_signing_key_from_jwt', lambda self, token: SimpleNamespace(key='test-key'),
    )
    monkeypatch.setattr(auth.jwt, 'decode', lambda token, key, **kwargs: {
        'sub': 'us09-chair', 'realm_access': {'roles': ['chair']}, 'azp': 'frontend',
    } if token == 'us09-chair-token' else {})
    app = create_app({
        'TESTING': True,
        'DATABASE_URL': os.environ['TEST_DATABASE_URL'],
        'KEYCLOAK_ISSUER': 'http://localhost:8080/realms/cmt',
        'KEYCLOAK_JWKS_URL': 'http://keycloak:8080/realms/cmt/protocol/openid-connect/certs',
        'KEYCLOAK_CLIENT_ID': 'frontend',
    })
    engine = app.extensions['db_engine']
    now = datetime(2026, 11, 16, 12)
    timestamps = {'created_at': now, 'updated_at': now}
    with Session(engine) as session, session.begin():
        session.add(User(id='us09-chair', firstname='Test', lastname='Chair', email='us09@example.test', **timestamps))
        session.flush()
        session.add(UserRole(id='us09-chair-role', user_id='us09-chair', role_id='chair'))
        session.add_all([
            Paper(id='us09-paper', user_id='us09-chair', pdf='synthetic.pdf', title='Test', abstract='Test', authors='Test Author', metadata_version='us09-version', **timestamps),
            Conference(id='us09-conference', user_id='us09-chair', title='Test', description='Test', deadline=now, **timestamps),
        ])
        session.flush()
        session.add(Submission(id='us09-submission', user_id='us09-chair', paper_id='us09-paper',
                               conference_id='us09-conference', **timestamps))

    url = '/api/conferences/us09-conference/submissions/us09-submission/decision'
    client = app.test_client()
    client.environ_base['HTTP_AUTHORIZATION'] = 'Bearer us09-chair-token'

    lock_checked = False

    def verify_submission_lock(session, flush_context, instances):
        nonlocal lock_checked
        if lock_checked or session.get_bind() is not engine:
            return
        # Confirm the route's row locks block concurrent writes to the submission and paper.
        lock_checked = True
        concurrent_writes = [
            update(Submission).where(Submission.id == 'us09-submission').values(status='withdrawn'),
            update(Paper).where(Paper.id == 'us09-paper').values(title='Concurrent edit'),
        ]
        with schema_engine.connect() as other:
            for write in concurrent_writes:
                with pytest.raises(DBAPIError, match='lock timeout'), other.begin():
                    other.execute(text("SET LOCAL lock_timeout = '100ms'"))
                    other.execute(write)


    event.listen(Session, 'before_flush', verify_submission_lock)
    try:
        assert client.put(url, json={'decision': 'accepted', 'paperVersion': 'us09-version'}).status_code == 200
    finally:
        event.remove(Session, 'before_flush', verify_submission_lock)
    assert lock_checked
    with Session(engine) as session:
        submission = session.get(Submission, 'us09-submission')
        assert submission is not None
        assert submission.decision_released_at is None
        assert session.scalar(select(DecisionAudit.action)) == 'accepted'
        revision = session.get(DecisionPaperRevision, submission.decision_revision_id)
        assert revision is not None
        assert revision.paper_version == 'us09-version'

    def invalid_audit_actor(mapper, connection, target):
        target.actor_id = 'nonexistent-actor'

    event.listen(DecisionAudit, 'before_insert', invalid_audit_actor)
    try:
        response = client.put(url, json={'decision': 'rejected', 'paperVersion': 'us09-version'})
        assert response.status_code == 503
        body = response.json
        assert body is not None and body['referenceId']
    finally:
        event.remove(DecisionAudit, 'before_insert', invalid_audit_actor)
    with Session(engine) as session:
        submission = session.get(Submission, 'us09-submission')
        assert submission is not None
        assert submission.status == 'accepted'
        assert list(session.scalars(select(DecisionAudit.action))) == ['accepted']
        assert len(session.scalars(select(DecisionPaperRevision)).all()) == 1
    assert client.put(url, json={'decision': 'rejected', 'paperVersion': 'us09-version'}).status_code == 200
    with Session(engine) as session:
        submission = session.get(Submission, 'us09-submission')
        assert submission is not None
        assert submission.status == 'rejected'
        assert set(session.scalars(select(DecisionAudit.action))) == {'accepted', 'rejected'}
    # The migration must refuse to discard recorded paper revisions.
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv('DATABASE_URL', os.environ['TEST_DATABASE_URL'])
        with pytest.raises(DBAPIError, match='decision paper revisions exist'):
            command.downgrade(Config('alembic.ini'), '0006_submission_conference')
    with engine.begin() as connection:
        connection.execute(text('DELETE FROM decision_audit'))
        connection.execute(text('DELETE FROM "Submission" WHERE "ID" = \'us09-submission\''))
        connection.execute(text('DELETE FROM decision_paper_revision'))
        connection.execute(text('DELETE FROM "Conference" WHERE "ID" = \'us09-conference\''))
        connection.execute(text('DELETE FROM "Papers" WHERE "ID" = \'us09-paper\''))
        connection.execute(text('DELETE FROM "Users" WHERE "ID" = \'us09-chair\''))
    engine.dispose()
