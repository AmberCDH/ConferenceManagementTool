"""Decision transitions for a submitted paper."""

from io import BytesIO

import pytest
from pypdf import PdfWriter

from app.errors import ValidationError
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
        data={"pdf": (BytesIO(_pdf()), "paper.pdf"), "userId": "user-1"},
        content_type="multipart/form-data",
    )
    assert upload.status_code == 201
    response = client.post("/api/papers", json={
        "userId": "user-1",
        "pdf": upload.json["pdf"],
        "title": "Paper title",
        "abstract": "Paper abstract",
    })
    assert response.status_code == 201
    return response.json["id"]


def _decide(app, paper_id: str, decision: str):
    with app.app_context():
        return PaperService().decide(paper_id, decision)


@pytest.mark.parametrize("decision", [PaperDecision.ACCEPTED, PaperDecision.REJECTED])
def test_decide_moves_a_pending_paper_to_a_final_state(app, client, decision):
    paper_id = _submit(client)
    assert _decide(app, paper_id, decision.value).decision == decision.value
    assert client.get(f"/api/papers/{paper_id}").json["desicion"] == decision.value


def test_decide_rejects_transitions_out_of_a_final_state(app, client):
    paper_id = _submit(client)
    _decide(app, paper_id, PaperDecision.ACCEPTED.value)

    with pytest.raises(ValidationError) as error:
        _decide(app, paper_id, PaperDecision.REJECTED.value)
    assert str(error.value) == "cannot change the decision from accepted to rejected"
    assert client.get(f"/api/papers/{paper_id}").json["desicion"] == "accepted"


def test_decide_is_idempotent_for_the_current_state(app, client):
    paper_id = _submit(client)
    assert _decide(app, paper_id, "accepted").decision == "accepted"
    assert _decide(app, paper_id, "accepted").decision == "accepted"


def test_decide_rejects_unknown_values(app, client):
    paper_id = _submit(client)

    with pytest.raises(ValidationError) as error:
        _decide(app, paper_id, "maybe")
    assert str(error.value) == "unknown decision"


def test_decide_returns_none_for_an_unknown_paper(app):
    assert _decide(app, "missing", "accepted") is None
