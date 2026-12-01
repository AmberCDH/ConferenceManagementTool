from sqlalchemy.exc import OperationalError

from app.repositories.paper_repository import PaperRepository


def test_unknown_routes_return_json(client):
    response = client.get("/api/missing")
    assert response.status_code == 404
    assert response.json == {"error": "Not Found"}


def test_wrong_methods_return_json(client):
    response = client.delete("/api/papers")
    assert response.status_code == 405
    assert response.json == {"error": "Method Not Allowed"}


def test_database_failures_are_generic(client, monkeypatch):
    def explode(self, paper_id):
        raise OperationalError(
            "SELECT * FROM Papers WHERE token = 'secret-token'",
            {"token": "secret-token"},
            RuntimeError("driver detail"),
        )

    monkeypatch.setattr(PaperRepository, "find_by_id", explode)
    response = client.get("/api/papers/anything")
    assert response.status_code == 503
    assert response.json == {"error": "database unavailable"}
    assert "secret-token" not in response.get_data(as_text=True)
