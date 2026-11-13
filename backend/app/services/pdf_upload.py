"""Validation of untrusted PDF uploads before anything is written to disk."""

from werkzeug.datastructures import FileStorage

from app.models.paper import PaperValidationError

MAX_PDF_BYTES = 10 * 1024 * 1024
_SIGNATURE = b"%PDF-"
_DIRECTION_CONTROLS = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def read_pdf_upload(upload: FileStorage) -> bytes:
    """Return the PDF payload of an upload or raise PaperValidationError."""
    filename = upload.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise PaperValidationError("only PDF files are accepted")
    if _DIRECTION_CONTROLS.intersection(filename):
        raise PaperValidationError("the file name contains direction control characters")

    data = upload.stream.read(MAX_PDF_BYTES + 1)
    if not data:
        raise PaperValidationError("the uploaded PDF is empty")
    if len(data) > MAX_PDF_BYTES:
        raise PaperValidationError("the PDF must be at most 10 MB")
    if not data.startswith(_SIGNATURE):
        raise PaperValidationError("the uploaded file is not a valid PDF")
    return data
