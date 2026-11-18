"""Validation of untrusted PDF uploads before anything is written to disk."""

from werkzeug.datastructures import FileStorage

from app.errors import ValidationError
from app.models.paper import DIRECTION_CONTROLS
from app.services.content_screening import screen_pdf_bytes

MAX_PDF_BYTES = 10 * 1024 * 1024
_SIGNATURE = b"%PDF-"


def read_pdf_upload(upload: FileStorage) -> bytes:
    """Return the PDF payload of an upload or raise ValidationError."""
    filename = upload.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise ValidationError("only PDF files are accepted")
    if DIRECTION_CONTROLS.intersection(filename):
        raise ValidationError("the file name contains direction control characters")

    data = upload.stream.read(MAX_PDF_BYTES + 1)
    if not data:
        raise ValidationError("the uploaded PDF is empty")
    if len(data) > MAX_PDF_BYTES:
        raise ValidationError("the PDF must be at most 10 MB")
    if not data.startswith(_SIGNATURE):
        raise ValidationError("the uploaded file is not a valid PDF")
    screen_pdf_bytes(data)
    return data
