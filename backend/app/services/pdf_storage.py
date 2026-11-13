"""Filesystem storage for accepted PDFs."""

import os
import re
import uuid
from pathlib import Path

from app.models.paper import PaperValidationError

_STORED_PDF = re.compile(r"^[0-9a-f]{32}\.pdf$")


class PdfStorage:
    def __init__(self, directory: Path | str):
        self.directory = Path(directory)

    def save(self, data: bytes) -> str:
        """Write the payload under a random name and return that reference."""
        self.directory.mkdir(parents=True, exist_ok=True)
        reference = f"{uuid.uuid4().hex}.pdf"
        temporary = self.directory / f".{reference}.tmp"
        try:
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as destination:
                destination.write(data)
            os.replace(temporary, self.directory / reference)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise
        return reference

    def path(self, reference: str) -> Path:
        """Return the stored file for a reference or raise PaperValidationError."""
        if not _STORED_PDF.fullmatch(reference):
            raise PaperValidationError("pdf must be a reference returned by the upload endpoint")
        path = self.directory / reference
        if not path.is_file():
            raise PaperValidationError("the uploaded PDF was not found")
        return path
