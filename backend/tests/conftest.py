from datetime import datetime

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app import create_app
from app.db import Base
from app.models import User


@pytest.fixture
def app(tmp_path):
    application = create_app({
        "TESTING": True,
        "DATABASE_URL": f"sqlite+pysqlite:///{tmp_path / 'test.db'}",
        "UPLOAD_DIR": tmp_path / "papers",
    })
    engine = application.extensions["db_engine"]

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys = ON")

    Base.metadata.create_all(engine)
    now = datetime(2026, 1, 1)
    with Session(engine) as session, session.begin():
        session.add_all([
            User(
                id="user-1", firstname="Test", lastname="User",
                email="test@example.test", created_at=now, updated_at=now,
            ),
            User(
                id="user-2", firstname="Other", lastname="Reviewer",
                email="reviewer@example.test", created_at=now, updated_at=now,
            ),
        ])
    yield application
    engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()
