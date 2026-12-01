"""Parse PDFs in a child process with platform-dependent resource limits."""

import json
import os
import subprocess
import sys
from pathlib import Path

from app.errors import ValidationError
from app.models.paper import PaperMetadata
from app.services.content_screening import MALICIOUS_PDF_MESSAGE
from app.services.pdf_metadata import read_metadata_and_text

_TIMEOUT_SECONDS = 10
_MEMORY_BYTES = int(os.environ.get("PDF_EXTRACTION_MEMORY_BYTES", str(512 * 1024 * 1024)))
_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_SAFE_MESSAGES = frozenset({
    "encrypted PDFs are not supported",
    "the PDF has too many pages",
    "could not read the uploaded PDF",
    MALICIOUS_PDF_MESSAGE,
})
_UNREADABLE = "could not read the uploaded PDF"


def extract_metadata(path: Path) -> PaperMetadata:
    """Parse in a child process with platform-dependent resource limits
    and a wall-clock timeout.
    """
    metadata, _ = extract_metadata_and_text(path)
    return metadata


def extract_metadata_and_text(path: Path) -> tuple[PaperMetadata, str]:
    """Parse the stored PDF in a child process and return (metadata, bounded text)."""
    try:
        completed = _run_worker(path)
    except (OSError, subprocess.SubprocessError):
        raise ValidationError(_UNREADABLE) from None

    if completed.returncode != 0:
        raise ValidationError(_UNREADABLE)
    try:
        outcome = json.loads(completed.stdout)
        if outcome["status"] != "ok":
            message = outcome.get("message")
            raise ValidationError(
                message if message in _SAFE_MESSAGES else _UNREADABLE,
            )
        text = outcome.get("text") or ""
        if not isinstance(text, str):
            raise ValueError("invalid text")
        return PaperMetadata(**outcome["metadata"]), text
    except ValidationError:
        raise
    except (KeyError, TypeError, ValueError):
        raise ValidationError(_UNREADABLE) from None


def _run_worker(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "app.services.pdf_sandbox", str(path)],
        capture_output=True,
        text=True,
        timeout=_TIMEOUT_SECONDS,
        env=_worker_environment(),
        check=False,
    )


def _worker_environment() -> dict[str, str]:
    environment = dict(os.environ)
    existing = environment.get("PYTHONPATH")
    root = str(_BACKEND_ROOT)
    environment["PYTHONPATH"] = f"{root}{os.pathsep}{existing}" if existing else root
    return environment


def _main(argv: list[str]) -> int:
    _limit_resources()
    try:
        metadata, raw_text = read_metadata_and_text(Path(argv[1]))
    except ValidationError as error:
        print(json.dumps({"status": "error", "message": str(error)}))
        return 0
    print(json.dumps({"status": "ok", "metadata": metadata.to_dict(), "text": raw_text}))
    return 0


def _limit_resources() -> None:
    """Apply CPU/memory limits where supported; the parent enforces the wall-clock timeout."""
    try:
        import resource
    except ImportError:
        return
    resource.setrlimit(resource.RLIMIT_AS, (_MEMORY_BYTES, _MEMORY_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU, (_TIMEOUT_SECONDS, _TIMEOUT_SECONDS))


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv))
