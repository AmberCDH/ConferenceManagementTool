from datetime import datetime
from types import SimpleNamespace

import pytest
from jwt import PyJWKClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app import auth, create_app
from app.db import Base
from app.models import Role, User

ISSUER = "http://localhost:8080/realms/cmt"
JWKS_URL = "http://keycloak:8080/realms/cmt/protocol/openid-connect/certs"
CLIENT_ID = "frontend"


@pytest.fixture
def fake_keycloak(monkeypatch):
    """Accept any bearer token and use its value as the Keycloak subject.

    Real token validation is covered by the authentication branch; these tests
    exercise what the paper routes do with an already-authenticated subject.
    """
    auth._jwks_client.cache_clear()
    monkeypatch.setattr(
        PyJWKClient,
        "get_signing_key_from_jwt",
        lambda self, token: SimpleNamespace(key="test-key"),
    )
    monkeypatch.setattr(
        auth.jwt,
        "decode",
        lambda token, key, **kwargs: {"sub": token, "azp": CLIENT_ID},
    )


@pytest.fixture
def app(tmp_path):
    application = create_app({
        "TESTING": True,
        "DATABASE_URL": f"sqlite+pysqlite:///{tmp_path / 'test.db'}",
        "UPLOAD_DIR": tmp_path / "papers",
        "KEYCLOAK_ISSUER": ISSUER,
        "KEYCLOAK_JWKS_URL": JWKS_URL,
        "KEYCLOAK_CLIENT_ID": CLIENT_ID,
    })
    engine = application.extensions["db_engine"]

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys = ON")

    Base.metadata.create_all(engine)
    now = datetime(2026, 1, 1)
    with Session(engine) as session, session.begin():
        session.add_all([
            Role(id="chair", role="chair"),
            Role(id="author", role="author"),
            Role(id="reviewer", role="reviewer"),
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


def _authenticated_client(application, user_id: str):
    client = application.test_client()
    client.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {user_id}"
    return client


@pytest.fixture
def client(app, fake_keycloak):
    """A client authenticated as user-1."""
    return _authenticated_client(app, "user-1")


@pytest.fixture
def other_client(app, fake_keycloak):
    """A client authenticated as user-2."""
    return _authenticated_client(app, "user-2")


@pytest.fixture
def anonymous_client(app):
    """A client with no Authorization header."""
    return app.test_client()
