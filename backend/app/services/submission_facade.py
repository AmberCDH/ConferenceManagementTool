"""Paper submission workflow, mirroring SubmissionFacade in the class diagram."""

import logging
from pathlib import Path

from werkzeug.datastructures import FileStorage

from app.errors import ServiceUnavailable
from app.models.identity import KeycloakIdentity
from app.models.paper import CreatePaper, ExtractedMetadata
from app.models.schema import Paper
from app.repositories.user_repository import UserRepository
from app.services.ai_extraction_service import AIExtractionService
from app.services.ollama_adapter import OllamaError, OllamaTimeoutError
from app.services.paper_service import PaperService
from app.services.pdf_metadata import merge_metadata
from app.services.pdf_sandbox import (
    extract_metadata as extract_pdf_metadata,
    extract_metadata_and_text,
)
from app.services.pdf_storage import PdfStorage
from app.services.pdf_upload import read_pdf_upload

logger = logging.getLogger(__name__)


class SubmissionFacade:
    def __init__(
        self,
        upload_dir: Path | str,
        paper_service: PaperService | None = None,
        user_repository: UserRepository | None = None,
        ai_extraction_service: AIExtractionService | None = None,
    ):
        self.storage = PdfStorage(upload_dir)
        self.paper_service = paper_service or PaperService()
        self.user_repository = user_repository or UserRepository()
        self.ai_extraction_service = ai_extraction_service

    def create_submission(self, create: CreatePaper) -> Paper:
        return self.paper_service.create_paper(create)

    def submit(self, create: CreatePaper, identity: KeycloakIdentity) -> Paper:
        path = self.storage.owned_path(create.pdf, create.user_id)
        extract_pdf_metadata(path)
        self.user_repository.ensure(identity)
        return self.create_submission(create)

    def update_metadata(
        self, paper_id: str, owner: str, changes: dict[str, str | None],
    ) -> Paper | None:
        return self.paper_service.update_paper(paper_id, owner, changes)

    def find_paper(self, paper_id: str) -> Paper | None:
        return self.paper_service.repository.find_by_id(paper_id)

    def process_pdf(self, upload: FileStorage, uploader: str) -> str:
        return self.storage.save(read_pdf_upload(upload), uploader)

    def extract_metadata(self, pdf: str, requester: str) -> ExtractedMetadata:
        path = self.storage.owned_path(pdf, requester)
        if self.ai_extraction_service is None:
            return extract_pdf_metadata(path)

        fallback, text = extract_metadata_and_text(path)
        if not text.strip():
            return fallback

        try:
            ai_metadata = self.ai_extraction_service.extract_metadata(text)
        except OllamaTimeoutError as error:
            logger.warning("AI metadata extraction timed out")
            raise ServiceUnavailable("AI metadata extraction timed out") from error
        except OllamaError:
            logger.warning("AI metadata extraction failed; falling back to PDF heuristics")
            return fallback
        return merge_metadata(ai_metadata, fallback)
