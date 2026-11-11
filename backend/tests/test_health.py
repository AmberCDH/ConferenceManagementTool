from unittest.mock import patch

import pytest
from sqlalchemy.exc import OperationalError

from app import create_app


@pytest.fixture
def app():
    application = create_app({"TESTING": True, "DATABASE_URL": "sqlite+pysqlite:///:memory:"})
    yield application
    application.extensions["db_engine"].dispose()


def test_health_does_not_need_database(app):
    with patch("app.routes.health.get_engine", side_effect=AssertionError("DB accessed")):
        response = app.test_client().get("/api/health")
    assert response.status_code == 200
    assert response.json == {"status": "ok"}


def test_readiness_queries_database(app):
    response = app.test_client().get("/api/ready")
    assert response.status_code == 200
    assert response.json == {"status": "ok"}


def test_database_failure_returns_503_without_connection_details(app, caplog):
    error = OperationalError("SELECT 1", {}, Exception("secret-password"))
    with patch("app.routes.health.get_engine") as engine:
        engine.return_value.connect.side_effect = error
        response = app.test_client().get("/api/ready")
    assert response.status_code == 503
    assert response.json == {"status": "unavailable"}
    assert "secret-password" not in response.text + caplog.text


def test_unknown_route_returns_json(app):
    response = app.test_client().get("/api/missing")
    assert response.status_code == 404
    assert response.json == {"error": "Not Found"}
