"""PostgreSQL integration tests for the Task 2.1 ERD + RBAC schema."""

from datetime import datetime
import os

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.models import Conference, Feedback, Paper, Role, Submission, User, UserRole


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
        command.upgrade(config, "head")
        command.downgrade(config, "0001")
        assert "users" in inspect(engine).get_table_names()
        command.upgrade(config, "head")
        command.check(config)
    yield engine
    engine.dispose()


def test_erd_table_and_column_names(schema_engine):
    expected = {
        "Users": ["ID", "firstname", "lastname", "email", "createdAt", "updatedAt"],
        "Roles": ["ID", "role"],
        "UsersRoles": ["ID", "userId", "roleId"],
        "Conference": ["ID", "userId", "deadline", "website", "title", "description", "createdAt", "updatedAt"],
        "Submission": ["ID", "userId", "paperId", "createdAt", "updatedAt", "conferenceId"],
        "Papers": ["ID", "userId", "pdf", "title", "abstract", "summary", "conclusion", "desicion", "createdAt", "updatedAt"],
        "Feedback": ["ID", "userId", "paperId", "score", "commentary", "createdAt", "updatedAt"],
    }
    schema = inspect(schema_engine)
    assert set(schema.get_table_names()) == {*expected, "alembic_version"}
    for table, columns in expected.items():
        assert [column["name"] for column in schema.get_columns(table)] == columns
        assert schema.get_pk_constraint(table)["constrained_columns"] == ["ID"]


def test_erd_foreign_keys(schema_engine):
    expected = {
        "UsersRoles": {"userId": "Users", "roleId": "Roles"},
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


def test_store_linked_erd_records(schema_engine):
    now = datetime(2026, 11, 11, 12)
    timestamps = {"createdAt": now, "updatedAt": now}
    with schema_engine.connect() as connection, connection.begin() as transaction:
        # Verify seeded roles from 0003 exist
        seeded_roles = set(connection.scalars(select(Role.role)).all())
        assert seeded_roles == {"chair", "author", "reviewer"}

        connection.execute(User.__table__.insert(), {
            "ID": "user-1", "firstname": "Test", "lastname": "User", "email": "test@example.test", **timestamps,
        })
        connection.execute(UserRole.__table__.insert(), {
            "ID": "ur-1", "userId": "user-1", "roleId": "chair",
        })
        connection.execute(Conference.__table__.insert(), {
            "ID": "conference-1", "userId": "user-1", "deadline": now,
            "website": "https://example.test", "title": "Test conference", "description": "Test", **timestamps,
        })
        connection.execute(Paper.__table__.insert(), {
            "ID": "paper-1", "userId": "user-1", "pdf": "test.pdf", "title": "Test paper",
            "abstract": "Test abstract", "desicion": "accepted", **timestamps,
        })
        connection.execute(Submission.__table__.insert(), {
            "ID": "submission-1", "userId": "user-1", "paperId": "paper-1",
            "conferenceId": "conference-1", **timestamps,
        })
        connection.execute(Feedback.__table__.insert(), {
            "ID": "feedback-1", "userId": "user-1", "paperId": "paper-1", "score": 4,
            "commentary": "Test feedback", **timestamps,
        })
        # Verify nullable draft feedback (reviewer assignment before review submission)
        connection.execute(Feedback.__table__.insert(), {
            "ID": "feedback-2", "userId": "user-1", "paperId": "paper-1", "score": None,
            "commentary": None, **timestamps,
        })
        assert connection.execute(
            select(Paper.decision, Feedback.score)
            .join(Feedback)
            .where(Feedback.id == "feedback-1")
        ).one() == ("accepted", 4)
        transaction.rollback()