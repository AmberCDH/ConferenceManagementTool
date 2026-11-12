from datetime import datetime
from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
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
        session.add(User(
            id="user-1", firstname="Test", lastname="User",
            email="test@example.test", created_at=now, updated_at=now,
        ))
    yield application
    engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def _pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    page = writer.pages[0]
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}),
    })
    lines = [
        "A Test Paper",
        "Jane Doe, John Roe",
        "Abstract",
        "This is the abstract of the paper.",
        "Introduction",
        "Body text here.",
        "Conclusion",
        "This is the conclusion of the paper.",
    ]
    operators = ["BT", "/F1 12 Tf", "72 720 Td", "14 TL"]
    for index, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if index:
            operators.append("T*")
        operators.append(f"({escaped}) Tj")
    operators.append("ET")
    stream = DecodedStreamObject()
    stream.set_data("\n".join(operators).encode())
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.add_metadata({"/Title": "A Test Paper", "/Author": "Jane Doe, John Roe"})
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _upload(client) -> tuple[str, bytes]:
    data = _pdf_bytes()
    response = client.post(
        "/api/papers/pdf",
        data={"pdf": (BytesIO(data), "paper.pdf")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    return response.json["pdf"], data


def test_paper_submission_flow(app, client):
    pdf, data = _upload(client)
    assert pdf.endswith(".pdf")
    assert (app.config["UPLOAD_DIR"] / pdf).read_bytes() == data

    metadata = client.post("/api/papers/extract-metadata", json={"pdf": pdf})
    assert metadata.status_code == 200
    assert metadata.json == {
        "title": "A Test Paper",
        "authors": "Jane Doe, John Roe",
        "abstract": "This is the abstract of the paper.",
        "summary": None,
        "conclusion": "This is the conclusion of the paper.",
    }

    response = client.post("/api/papers", json={
        "userId": "user-1",
        "pdf": pdf,
        "title": metadata.json["title"],
        "abstract": metadata.json["abstract"],
        "summary": "A short summary.",
        "conclusion": metadata.json["conclusion"],
        "authors": metadata.json["authors"],
        "desicion": "pending",
    })
    assert response.status_code == 201
    paper = response.json
    assert paper["userId"] == "user-1"
    assert paper["pdf"] == pdf
    assert paper["summary"] == "A short summary."
    assert paper["authors"] == "Jane Doe, John Roe"
    assert paper["desicion"] == "pending"
    assert paper["createdAt"].endswith("Z")
    assert paper["updatedAt"].endswith("Z")

    response = client.get(f"/api/papers/{paper['id']}")
    assert response.status_code == 200
    assert response.json == paper

    response = client.patch(f"/api/papers/{paper['id']}", json={
        "title": "Updated title",
        "desicion": "accepted",
    })
    assert response.status_code == 200
    assert response.json["title"] == "Updated title"
    assert response.json["desicion"] == "accepted"
    assert response.json["abstract"] == paper["abstract"]
    assert response.json["createdAt"] == paper["createdAt"]

    assert client.get(f"/api/papers/{paper['id']}").json["title"] == "Updated title"


def test_upload_rejects_a_file_that_is_not_pdf(app, client):
    response = client.post(
        "/api/papers/pdf",
        data={"pdf": (BytesIO(b"not a pdf"), "paper.pdf")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert response.json == {"error": "the uploaded file is not a valid PDF"}
    assert not (app.config["UPLOAD_DIR"]).exists()


def test_upload_requires_a_pdf_extension(client):
    response = client.post(
        "/api/papers/pdf",
        data={"pdf": (BytesIO(_pdf_bytes()), "paper.txt")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert response.json == {"error": "only PDF files are accepted"}


def test_extract_rejects_unknown_or_unsafe_pdf_reference(client):
    response = client.post("/api/papers/extract-metadata", json={"pdf": "../secret.pdf"})
    assert response.status_code == 400
    assert response.json == {"error": "pdf must be a reference returned by the upload endpoint"}

    response = client.post("/api/papers/extract-metadata", json={"pdf": "0" * 32 + ".pdf"})
    assert response.status_code == 400
    assert response.json == {"error": "the uploaded PDF was not found"}


def test_submit_requires_an_uploaded_pdf(client):
    response = client.post("/api/papers", json={
        "userId": "user-1",
        "pdf": "0" * 32 + ".pdf",
        "title": "Title",
        "abstract": "Abstract",
    })
    assert response.status_code == 400
    assert response.json == {"error": "the uploaded PDF was not found"}


def test_submit_rejects_unknown_user(client):
    pdf, _ = _upload(client)
    response = client.post("/api/papers", json={
        "userId": "missing-user",
        "pdf": pdf,
        "title": "Title",
        "abstract": "Abstract",
    })
    assert response.status_code == 422
    assert response.json == {"error": "userId must reference an existing user"}


@pytest.mark.parametrize("payload", [
    [],
    {"pdf": "0" * 32 + ".pdf", "title": "Title", "abstract": "Abstract"},
    {"userId": "user-1", "pdf": "0" * 32 + ".pdf", "title": "", "abstract": "Abstract"},
    {"userId": "user-1", "pdf": "0" * 32 + ".pdf", "title": "Title", "abstract": "Abstract", "decision": "accepted"},
])
def test_submit_validates_the_request_entity(client, payload):
    response = client.post("/api/papers", json=payload)
    assert response.status_code == 400


def test_update_validates_fields_and_requires_a_paper(client):
    response = client.patch("/api/papers/missing", json={"title": "Title"})
    assert response.status_code == 404
    assert response.json == {"error": "paper not found"}

    response = client.patch("/api/papers/missing", json={})
    assert response.status_code == 400
    assert response.json == {"error": "at least one paper field is required"}

    response = client.patch("/api/papers/missing", json={"decision": "accepted"})
    assert response.status_code == 400
    assert response.json == {"error": "unknown field(s): decision"}


def test_get_unknown_paper_returns_not_found(client):
    response = client.get("/api/papers/missing")
    assert response.status_code == 404
    assert response.json == {"error": "paper not found"}
