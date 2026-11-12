"""Paper submission workflow, mirroring SubmissionFacade in the class diagram."""

import os
import re
import uuid
from pathlib import Path

from pypdf import PdfReader
from werkzeug.datastructures import FileStorage

from app.models.paper import CreatePaper, PaperMetadata
from app.models.schema import Paper
from app.services.paper_service import PaperService

MAX_PDF_BYTES = 10 * 1024 * 1024
_MAX_PAGES = 10
_MAX_TEXT = 200_000
_MAX_SECTION = 8_000
_STORED_PDF = re.compile(r"^[0-9a-f]{32}\.pdf$")
_SECTION_END = r"\b(?:keywords?|introduction)\b"
_CONCLUSION_END = r"\b(?:references|bibliography|acknowledg(?:e)?ments?|appendix)\b"


class SubmissionFacade:
    def __init__(self, upload_dir: Path | str, paper_service: PaperService | None = None):
        self.upload_dir = Path(upload_dir)
        self.paper_service = paper_service or PaperService()

    def create_submission(self, create: CreatePaper) -> Paper:
        return self.paper_service.create_paper(create)

    def submit(self, create: CreatePaper) -> Paper:
        # Submitting must reference a PDF that was accepted by process_pdf().
        self._stored_pdf(create.pdf)
        return self.create_submission(create)

    def update_metadata(self, paper_id: str, changes: dict[str, str | None]) -> Paper | None:
        return self.paper_service.update_paper(paper_id, changes)

    def find_paper(self, paper_id: str) -> Paper | None:
        return self.paper_service.repository.find_by_id(paper_id)

    def process_pdf(self, upload: FileStorage) -> str:
        filename = upload.filename or ""
        if not filename.lower().endswith(".pdf"):
            raise ValueError("only PDF files are accepted")

        data = upload.stream.read(MAX_PDF_BYTES + 1)
        if not data:
            raise ValueError("the uploaded PDF is empty")
        if len(data) > MAX_PDF_BYTES:
            raise ValueError("the PDF must be at most 10 MB")
        if not data.startswith(b"%PDF-"):
            raise ValueError("the uploaded file is not a valid PDF")

        self.upload_dir.mkdir(parents=True, exist_ok=True)
        reference = f"{uuid.uuid4().hex}.pdf"
        temporary = self.upload_dir / f".{reference}.tmp"
        try:
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as destination:
                destination.write(data)
            os.replace(temporary, self.upload_dir / reference)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise
        return reference

    def extract_metadata(self, pdf: str) -> PaperMetadata:
        path = self._stored_pdf(pdf)
        try:
            reader = PdfReader(str(path), strict=False)
        except Exception as error:
            raise ValueError("could not read the uploaded PDF") from error
        if reader.is_encrypted:
            raise ValueError("encrypted PDFs are not supported")

        info = reader.metadata
        title = _clean(getattr(info, "title", None), 255)
        authors = _clean(getattr(info, "author", None), 255)

        chunks: list[str] = []
        for index, page in enumerate(reader.pages):
            if index >= _MAX_PAGES:
                break
            try:
                page_text = page.extract_text() or ""
            except Exception:  # noqa: BLE001 - one broken page must not fail extraction
                page_text = ""
            chunks.append(page_text)

        raw_text = "\n".join(chunks)[:_MAX_TEXT]
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

        if title is None and lines:
            candidate = lines[0]
            if len(candidate) <= 255 and "abstract" not in candidate.lower():
                title = candidate
        if authors is None and len(lines) > 1:
            candidate = lines[1]
            if len(candidate) <= 255 and "abstract" not in candidate.lower():
                authors = candidate

        return PaperMetadata(
            title=title,
            authors=authors,
            abstract=_section(raw_text, r"abstract", _SECTION_END, last=False),
            summary=_section(raw_text, r"summary", _SECTION_END, last=False),
            conclusion=_section(raw_text, r"conclusions?", _CONCLUSION_END, last=True),
        )

    def _stored_pdf(self, pdf: str) -> Path:
        if not _STORED_PDF.fullmatch(pdf):
            raise ValueError("pdf must be a reference returned by the upload endpoint")
        path = self.upload_dir / pdf
        if not path.is_file():
            raise ValueError("the uploaded PDF was not found")
        return path


def _section(text: str, heading: str, end: str, *, last: bool) -> str | None:
    # Prefer headings that occupy their own line; prose may mention a heading word later.
    line_matches = list(re.finditer(
        rf"^[ \t]*(?:{heading})[ \t]*[:\u2014\u2013-]?[ \t]*", text,
        re.IGNORECASE | re.MULTILINE,
    ))
    if line_matches:
        match = line_matches[-1] if last else line_matches[0]
    else:
        match = re.search(
            rf"\b{heading}\b[ \t]*[:\u2014\u2013-]?[ \t]*", text, re.IGNORECASE,
        )
        if match is None:
            return None
    remainder = text[match.end():]
    end_match = re.search(end, remainder, re.IGNORECASE)
    body = remainder[:end_match.start()] if end_match else remainder
    body = body.strip(" :\u2014\u2013-")
    return _clean(body, _MAX_SECTION)


def _clean(value: object, max_length: int) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(str(value).split())
    if not cleaned:
        return None
    return cleaned[:max_length]
