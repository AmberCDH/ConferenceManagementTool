"""Metadata extraction from a stored PDF, bounded by page and text limits."""

import re
from pathlib import Path

from pypdf import PdfReader

from app.errors import ValidationError
from app.models.paper import ExtractedMetadata, PaperMetadata
from app.services.content_screening import screen_pdf_text

_MAX_DOCUMENT_PAGES = 100
_MAX_PAGES = 10
_MAX_TEXT = 200_000
_MAX_SECTION = 8_000
_SECTION_END = r"\b(?:keywords?|introduction)\b"
_CONCLUSION_END = r"\b(?:references|bibliography|acknowledg(?:e)?ments?|appendix)\b"


def read_metadata(path: Path) -> PaperMetadata:
    """Read a stored PDF and return bounded metadata or raise ValidationError."""
    metadata, _ = read_metadata_and_text(path)
    return metadata


def read_metadata_and_text(path: Path) -> tuple[PaperMetadata, str]:
    """Read a stored PDF and return (bounded metadata, bounded raw text)."""
    try:
        return _read_metadata_and_text(path)
    except ValidationError:
        raise
    except Exception as error:
        raise ValidationError("could not read the uploaded PDF") from error


def merge_metadata(primary: ExtractedMetadata, fallback: ExtractedMetadata) -> ExtractedMetadata:
    """Prefer non-empty fields from primary, falling back field-by-field."""
    return ExtractedMetadata(
        title=primary.title or fallback.title,
        authors=primary.authors or fallback.authors,
        abstract=primary.abstract or fallback.abstract,
        summary=primary.summary or fallback.summary,
        conclusion=primary.conclusion or fallback.conclusion,
    )


def _read_metadata_and_text(path: Path) -> tuple[PaperMetadata, str]:
    reader = PdfReader(str(path), strict=False)
    if reader.is_encrypted:
        raise ValidationError("encrypted PDFs are not supported")
    if len(reader.pages) > _MAX_DOCUMENT_PAGES:
        raise ValidationError("the PDF has too many pages")

    info = reader.metadata
    title = _clean(getattr(info, "title", None), 255)
    authors = _clean(getattr(info, "author", None), 255)

    raw_text = "\n".join(_page_texts(reader))[:_MAX_TEXT]
    screen_pdf_text(title)
    screen_pdf_text(authors)
    screen_pdf_text(raw_text)

    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

    if title is None and lines:
        candidate = lines[0]
        if len(candidate) <= 255 and "abstract" not in candidate.lower():
            title = candidate
    if authors is None and len(lines) > 1:
        candidate = lines[1]
        if len(candidate) <= 255 and "abstract" not in candidate.lower():
            authors = candidate

    metadata = PaperMetadata(
        title=title,
        authors=authors,
        abstract=_section(raw_text, r"abstract", _SECTION_END, last=False),
        summary=_section(raw_text, r"summary", _SECTION_END, last=False),
        conclusion=_section(raw_text, r"conclusions?", _CONCLUSION_END, last=True),
    )
    return metadata, raw_text


def _page_texts(reader: PdfReader) -> list[str]:
    chunks: list[str] = []
    for index, page in enumerate(reader.pages):
        if index >= _MAX_PAGES:
            break
        try:
            chunks.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001 - one broken page must not fail extraction
            chunks.append("")
    return chunks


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
