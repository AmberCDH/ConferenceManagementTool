import re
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


def _pdf_document(pages: list[list[str]], metadata: dict[str, str] | None = None) -> bytes:
    writer = PdfWriter()
    for lines in pages:
        writer.add_blank_page(width=612, height=792)
        page = writer.pages[-1]
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}),
        })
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
    if metadata:
        writer.add_metadata(metadata)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _pdf_bytes() -> bytes:
    return _pdf_document([[
        "A Test Paper",
        "Jane Doe, John Roe",
        "Abstract",
        "This is the abstract of the paper.",
        "Introduction",
        "Body text here.",
        "Conclusion",
        "This is the conclusion of the paper.",
    ]], {"/Title": "A Test Paper", "/Author": "Jane Doe, John Roe"})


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


RTLO = "\u202e"
MAX_PDF_BYTES = 10 * 1024 * 1024
_LONG_LINE = "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor"
_LONG_PAGE_LINES = 430


def _long_paper_bytes() -> bytes:
    filler = [_LONG_LINE] * _LONG_PAGE_LINES
    first_page = [
        "A Long Paper",
        "Jane Doe",
        "Abstract",
        "Abstract text " * 1_000,
        "Introduction",
        *filler,
    ]
    return _pdf_document([first_page, *([filler] * 11)])


def _upload_bytes(client, data: bytes, filename: str):
    return client.post(
        "/api/papers/pdf",
        data={"pdf": (BytesIO(data), filename)},
        content_type="multipart/form-data",
    )


def test_upload_accepts_a_long_paper_and_caps_extracted_text(app, client):
    data = _long_paper_bytes()
    assert len(data) > 300_000
    response = _upload_bytes(client, data, "long-paper.pdf")
    assert response.status_code == 201
    reference = response.json["pdf"]
    assert (app.config["UPLOAD_DIR"] / reference).read_bytes() == data

    metadata = client.post("/api/papers/extract-metadata", json={"pdf": reference})
    assert metadata.status_code == 200
    assert metadata.json["title"] == "A Long Paper"
    assert metadata.json["authors"] == "Jane Doe"
    assert len(metadata.json["abstract"]) == 8_000
    assert metadata.json["summary"] is None
    assert metadata.json["conclusion"] is None


def test_upload_rejects_a_pdf_over_the_size_limit(app, client):
    data = b"%PDF-1.4\n" + b"0" * MAX_PDF_BYTES
    response = _upload_bytes(client, data, "huge.pdf")
    assert response.status_code == 400
    assert response.json == {"error": "the PDF must be at most 10 MB"}
    assert not app.config["UPLOAD_DIR"].exists()


def test_extract_ignores_pages_after_the_tenth(client):
    pages = [[] for _ in range(10)] + [[
        "A Late Paper",
        "Abstract",
        "Late abstract",
        "Introduction",
        "Body",
    ]]
    upload = _upload_bytes(client, _pdf_document(pages), "late.pdf")
    assert upload.status_code == 201
    metadata = client.post("/api/papers/extract-metadata", json={"pdf": upload.json["pdf"]})
    assert metadata.status_code == 200
    assert metadata.json == {
        "title": None,
        "authors": None,
        "abstract": None,
        "summary": None,
        "conclusion": None,
    }


@pytest.mark.parametrize(("filename", "content"), [
    ("paper.docx", b"PK\x03\x04\x14\x00\x06\x00docx"),
    ("slides.pptx", b"PK\x03\x04\x14\x00\x06\x00pptx"),
    ("notes.txt", b"plain text"),
    ("metadata.json", b'{"title": "A Test Paper"}'),
])
def test_upload_rejects_office_and_plain_text_files(app, client, filename, content):
    response = _upload_bytes(client, content, filename)
    assert response.status_code == 400
    assert response.json == {"error": "only PDF files are accepted"}
    assert not app.config["UPLOAD_DIR"].exists()


@pytest.mark.parametrize("filename", [f"paper{RTLO}fdp.exe", f"paper{RTLO}fdp.doc"], ids=["exe", "doc"])
def test_upload_rejects_a_name_that_displays_as_pdf_without_a_pdf_extension(app, client, filename):
    response = _upload_bytes(client, _pdf_bytes(), filename)
    assert response.status_code == 400
    assert response.json == {"error": "only PDF files are accepted"}
    assert not app.config["UPLOAD_DIR"].exists()


@pytest.mark.parametrize("filename", [f"paper{RTLO}fdp.pdf", "paper\u202d.pdf", "paper\u2066.pdf"])
def test_upload_rejects_direction_control_characters_in_the_file_name(app, client, filename):
    response = _upload_bytes(client, _pdf_bytes(), filename)
    assert response.status_code == 400
    assert response.json == {"error": "the file name contains direction control characters"}
    assert not app.config["UPLOAD_DIR"].exists()


def test_upload_accepts_a_non_ascii_file_name_without_direction_controls(app, client):
    data = _pdf_bytes()
    response = _upload_bytes(client, data, "\u05de\u05d0\u05de\u05e8.pdf")
    assert response.status_code == 201
    reference = response.json["pdf"]
    assert re.fullmatch(r"[0-9a-f]{32}\.pdf", reference)
    assert (app.config["UPLOAD_DIR"] / reference).read_bytes() == data


@pytest.mark.parametrize("content", [
    b"%PDF-1.7\nthis body is not a PDF",
    (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\n"
    ),
], ids=["garbage-body", "truncated"])
def test_upload_keeps_a_corrupt_pdf_but_extract_rejects_it(client, content):
    upload = _upload_bytes(client, content, "corrupt.pdf")
    assert upload.status_code == 201
    metadata = client.post("/api/papers/extract-metadata", json={"pdf": upload.json["pdf"]})
    assert metadata.status_code == 400
    assert metadata.json == {"error": "could not read the uploaded PDF"}


def test_upload_rejects_an_empty_pdf(client):
    response = _upload_bytes(client, b"", "empty.pdf")
    assert response.status_code == 400
    assert response.json == {"error": "the uploaded PDF is empty"}
