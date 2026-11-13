"""HTTP adaptation for paper workflows, mirroring paperController in the diagram."""

from flask import current_app
from werkzeug.datastructures import FileStorage

from app.errors import NotFound, ServerError, ValidationError
from app.models.paper import (
    CreatePaper,
    allowed_fields,
    parse_update_payload,
    parse_user_id,
)
from app.models.schema import Paper
from app.services.submission_facade import SubmissionFacade

EXTRACT_FIELDS = frozenset({"pdf", "userId"})


class PaperController:
    def __init__(self, facade: SubmissionFacade):
        self.facade = facade

    def upload_pdf(self, upload: FileStorage | None, user_id: object):
        if upload is None:
            raise ValidationError("pdf file is required")
        try:
            reference = self.facade.process_pdf(upload, parse_user_id(user_id))
        except OSError:
            current_app.logger.exception("Could not store an uploaded paper")
            raise ServerError("could not store the PDF") from None
        return {"pdf": reference}, 201

    def extract_metadata(self, payload: object):
        reference, user_id = _upload_reference(payload)
        metadata = self.facade.extract_metadata(reference, user_id)
        return metadata.to_dict(), 200

    def submit_paper(self, payload: object):
        paper = self.facade.submit(CreatePaper.from_payload(payload))
        return _paper_to_dict(paper), 201

    def get_paper(self, paper_id: str):
        paper = self.facade.find_paper(paper_id)
        if paper is None:
            raise NotFound("paper not found")
        return _paper_to_dict(paper), 200

    def update_metadata(self, paper_id: str, payload: object):
        paper = self.facade.update_metadata(paper_id, parse_update_payload(payload))
        if paper is None:
            raise NotFound("paper not found")
        return _paper_to_dict(paper), 200


def _upload_reference(payload: object) -> tuple[str, str]:
    fields = allowed_fields(payload, EXTRACT_FIELDS)
    reference = fields.get("pdf")
    if not isinstance(reference, str) or not reference.strip():
        raise ValidationError("pdf is required")
    return reference.strip(), parse_user_id(fields.get("userId"))


def _paper_to_dict(paper: Paper) -> dict[str, object]:
    return {
        "id": paper.id,
        "userId": paper.user_id,
        "pdf": paper.pdf,
        "title": paper.title,
        "abstract": paper.abstract,
        "summary": paper.summary,
        "conclusion": paper.conclusion,
        "authors": paper.authors,
        "desicion": paper.decision,
        "createdAt": f"{paper.created_at.isoformat()}Z",
        "updatedAt": f"{paper.updated_at.isoformat()}Z",
    }
