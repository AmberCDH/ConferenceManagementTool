"""Filesystem storage for accepted PDFs."""

import os
import re
import uuid
from pathlib import Path

from app.errors import ValidationError

_STORED_PDF = re.compile(r"^[0-9a-f]{32}\.pdf$")


class PdfStorage:
    def __init__(self, directory: Path | str):
        self.directory = Path(directory)

    def save(self, data: bytes, uploader: str) -> str:
        """Write the payload for its uploader and return the reference."""
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.directory, 0o700)
        reference = f"{uuid.uuid4().hex}.pdf"
        temporary = self.directory / f".{reference}.tmp"
        owner_temporary = self.directory / f".{reference}.owner.tmp"
        owner_file = self.directory / f"{reference}.owner"
        try:
            self._write(owner_temporary, uploader.encode())
            self._write(temporary, data)
            # Each replacement is atomic; publishing the marker and PDF is not one transaction.
            os.replace(owner_temporary, owner_file)
            os.replace(temporary, self.directory / reference)
        except OSError:
            for leftover in (temporary, owner_temporary, owner_file):
                leftover.unlink(missing_ok=True)
            raise
        return reference

    def path(self, reference: str) -> Path:
        """Look up a stored PDF for an already-authorized reader."""
        if not _STORED_PDF.fullmatch(reference):
            raise ValidationError("pdf must be a reference returned by the upload endpoint")
        path = self.directory / reference
        if not path.is_file():
            raise ValidationError("the uploaded PDF was not found")
        return path

    def owned_path(self, reference: str, uploader: str) -> Path:
        """Look up a stored PDF only when the requester uploaded it."""
        path = self.path(reference)
        try:
            stored_uploader = (self.directory / f"{reference}.owner").read_text()
        except OSError:
            raise ValidationError("the uploaded PDF was not found") from None
        if stored_uploader != uploader:
            raise ValidationError("the uploaded PDF was not found")
        return path

    @staticmethod
    def _write(path: Path, payload: bytes) -> None:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as destination:
            destination.write(payload)
