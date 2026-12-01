"""HTTP adaptation for paper workflows, mirroring paperController in the diagram."""

from collections.abc import Mapping

from flask import current_app
from werkzeug.datastructures import FileStorage

from app.errors import Forbidden, NotFound, ServerError, ValidationError
from app.models.identity import KeycloakIdentity
from app.models.paper import (
    CreatePaper,
    allowed_fields,
    parse_update_payload,
    parse_user,
)
from app.models.schema import Paper
from app.services.submission_facade import SubmissionFacade

EXTRACT_FIELDS = frozenset({"pdf"})


class PaperController:
    def __init__(self, facade: SubmissionFacade):
        self.facade = facade

    def upload_pdf(self, upload: FileStorage | None, requester: object):
        if upload is None:
            raise ValidationError("pdf file is required")
        try:
            reference = self.facade.process_pdf(upload, parse_user(requester))
        except OSError:
            current_app.logger.exception("Could not store an uploaded paper")
            raise ServerError("could not store the PDF") from None
        return {"pdf": reference}, 201

    def extract_metadata(self, payload: object, requester: object):
        reference = _upload_reference(payload)
        metadata = self.facade.extract_metadata(reference, parse_user(requester))
        return metadata.to_dict(), 200

    def submit_paper(self, payload: object, claims: Mapping[str, object]):
        identity = KeycloakIdentity.from_claims(claims)
        paper = self.facade.submit(
            CreatePaper.from_payload(payload, identity.subject), identity,
        )
        return _author_view(paper), 201

    def get_paper(self, paper_id: str, requester: object):
        requester = parse_user(requester)
        paper = self.facade.find_paper(paper_id)
        if paper is None:
            raise NotFound("paper not found")
        if paper.user_id != requester:
            raise Forbidden("forbidden")
        return _author_view(paper), 200

    def update_metadata(self, paper_id: str, payload: object, requester: object):
        changes = parse_update_payload(payload)
        requester = parse_user(requester)
        paper = self.facade.find_paper(paper_id)
        if paper is None:
            raise NotFound("paper not found")
        if paper.user_id != requester:
            raise Forbidden("forbidden")
        paper = self.facade.update_metadata(paper_id, requester, changes)
        if paper is None:
            raise NotFound("paper not found")
        return _author_view(paper), 200


def _upload_reference(payload: object) -> str:
    fields = allowed_fields(payload, EXTRACT_FIELDS)
    reference = fields.get("pdf")
    if not isinstance(reference, str) or not reference.strip():
        raise ValidationError("pdf is required")
    return reference.strip()


def _author_view(paper: Paper) -> dict[str, object]:
    """Serialize author-facing paper metadata without exposing private decisions."""
    return {
        "id": paper.id,
        "userId": paper.user_id,
        "pdf": paper.pdf,
        "title": paper.title,
        "abstract": paper.abstract,
        "summary": paper.summary,
        "conclusion": paper.conclusion,
        "authors": paper.authors,
        "createdAt": f"{paper.created_at.isoformat()}Z",
        "updatedAt": f"{paper.updated_at.isoformat()}Z",
    }
