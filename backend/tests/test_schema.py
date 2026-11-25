"""PostgreSQL integration tests for the Task 2.1 ERD."""

from datetime import datetime
import os

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.models import Conference, Feedback, Paper, Submission, User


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
        command.upgrade(config, "head")
        with engine.begin() as connection:
            assert connection.execute(text(
                'SELECT deadline, "reviewDeadline" FROM "Conference" WHERE "ID" = :id'
            ), {"id": "legacy"}).one() == (datetime(2026, 12, 1, 12), None)
            assert connection.execute(text(
                'SELECT "ID", "conferenceId", status FROM "Submission" ORDER BY "ID"'
            )).all() == [
                ("legacy-submission", "legacy", "accepted"),
                ("unlinked-submission", None, "pending"),
            ]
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
        "Users": ["ID", "firstname", "lastname", "email", "createdAt", "updatedAt"],
        "Conference": ["ID", "userId", "deadline", "website", "title", "description",
                       "createdAt", "updatedAt", "reviewDeadline"],
        "Submission": ["ID", "userId", "paperId", "createdAt", "updatedAt", "conferenceId", "status"],
        "Papers": ["ID", "userId", "pdf", "title", "abstract", "summary", "conclusion", "desicion", "createdAt", "updatedAt", "authors"],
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
        "Conference": {"userId": "Users"},
        "Submission": {"userId": "Users", "paperId": "Papers", "conferenceId": "Conference"},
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
        connection.execute(User.__table__.insert(), {
            "ID": "user-1", "firstname": "Test", "lastname": "User", "email": "test@example.test", **timestamps,
        })
        connection.execute(Paper.__table__.insert(), {
            "ID": "paper-1", "userId": "user-1", "pdf": "test.pdf", "title": "Test paper",
            "abstract": "Test abstract", "authors": "Test Author", "desicion": "accepted", **timestamps,
        })
        connection.execute(Conference.__table__.insert(), {
            "ID": "conference-1", "userId": "user-1", "deadline": now,
            "website": "https://example.test", "title": "Test conference", "description": "Test", **timestamps,
        })
        connection.execute(Submission.__table__.insert(), {
            "ID": "submission-1", "userId": "user-1", "paperId": "paper-1", "conferenceId": "conference-1",
            **timestamps,
        })
        connection.execute(Feedback.__table__.insert(), {
            "ID": "feedback-1", "userId": "user-1", "paperId": "paper-1", "score": 4,
            "commentary": "Test feedback", **timestamps,
        })
        assert connection.execute(select(Paper.decision, Feedback.score).join(Feedback)).one() == ("accepted", 4)
        transaction.rollback()
