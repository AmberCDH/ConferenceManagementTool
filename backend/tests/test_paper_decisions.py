"""Decision transitions for a submitted paper."""

from datetime import datetime
from io import BytesIO

import pytest
from pypdf import PdfWriter

from app.errors import ValidationError
from app.repositories.paper_repository import PaperRepository
from app.services.paper_service import PaperDecision, PaperService


def _pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _submit(client) -> str:
    upload = client.post(
        "/api/papers/pdf",
        data={"pdf": (BytesIO(_pdf()), "paper.pdf")},
        content_type="multipart/form-data",
    )
    assert upload.status_code == 201
    response = client.post("/api/papers", json={
        "pdf": upload.json["pdf"],
        "title": "Paper title",
        "abstract": "Paper abstract",
        "authors": "Jane Doe",
    })
    assert response.status_code == 201
    return response.json["id"]


def _decide(app, paper_id: str, decision: str):
    with app.app_context():
        return PaperService().decide(paper_id, decision)


@pytest.mark.parametrize("decision", [PaperDecision.ACCEPTED, PaperDecision.REJECTED])
def test_decide_moves_a_pending_paper_to_a_final_state(app, client, decision):
    paper_id = _submit(client)
    decided = _decide(app, paper_id, decision.value)
    assert decided is not None
    assert decided.decision == decision.value
    response = client.get(f"/api/papers/{paper_id}")
    assert "desicion" not in response.json
    assert decision.value not in response.get_data(as_text=True)


def test_decide_rejects_transitions_out_of_a_final_state(app, client):
    paper_id = _submit(client)
    _decide(app, paper_id, PaperDecision.ACCEPTED.value)

    with pytest.raises(ValidationError) as error:
        _decide(app, paper_id, PaperDecision.REJECTED.value)
    assert str(error.value) == "cannot change the decision from accepted to rejected"
    response = client.get(f"/api/papers/{paper_id}")
    assert "desicion" not in response.json
    assert "accepted" not in response.get_data(as_text=True)


@pytest.mark.parametrize(("method", "kwargs"), [
    ("get", {}),
    ("patch", {"json": {"title": "Revised title"}}),
])
def test_an_unreleased_decision_is_hidden_from_the_author(app, client, method, kwargs):
    paper_id = _submit(client)
    decided = _decide(app, paper_id, PaperDecision.ACCEPTED.value)
    assert decided is not None
    assert decided.decision == "accepted"

    response = getattr(client, method)(f"/api/papers/{paper_id}", **kwargs)
    assert response.status_code == 200
    assert "desicion" not in response.json
    assert "accepted" not in response.get_data(as_text=True)


def test_decide_is_idempotent_for_the_current_state(app, client):
    paper_id = _submit(client)
    for _ in range(2):
        decided = _decide(app, paper_id, "accepted")
        assert decided is not None
        assert decided.decision == "accepted"


def test_decide_keeps_fields_edited_after_its_read(app, client, monkeypatch):
    paper_id = _submit(client)
    with app.app_context():
        repository = PaperRepository()
        stale = repository.find_by_id(paper_id)
        assert stale is not None
        repository.update(
            paper_id, {"title": "Revised title"}, datetime(2026, 1, 2),
        )

        monkeypatch.setattr(repository, "find_by_id", lambda _: stale)
        decided = PaperService(repository).decide(paper_id, "accepted")
    assert decided is not None
    assert decided.decision == "accepted"

    with app.app_context():
        stored = PaperRepository().find_by_id(paper_id)
        assert stored is not None
        assert stored.title == "Revised title"
        assert stored.decision == "accepted"


def test_decide_rejects_unknown_values(app, client):
    paper_id = _submit(client)

    with pytest.raises(ValidationError) as error:
        _decide(app, paper_id, "maybe")
    assert str(error.value) == "unknown decision"


def test_decide_returns_none_for_an_unknown_paper(app):
    assert _decide(app, "missing", "accepted") is None
