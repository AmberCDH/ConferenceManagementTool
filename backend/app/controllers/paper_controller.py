"""HTTP adaptation for paper workflows, mirroring paperController in the diagram."""

from flask import current_app
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.datastructures import FileStorage

from app.models.paper import CreatePaper, PaperValidationError, parse_update_payload
from app.models.schema import Paper
from app.services.submission_facade import SubmissionFacade


class PaperController:
    def __init__(self, facade: SubmissionFacade):
        self.facade = facade

    def upload_pdf(self, upload: FileStorage | None):
        if upload is None:
            return {"error": "pdf file is required"}, 400
        try:
            reference = self.facade.process_pdf(upload)
        except ValueError as error:
            return {"error": str(error)}, 400
        except OSError:
            current_app.logger.exception("Could not store an uploaded paper")
            return {"error": "could not store the PDF"}, 500
        return {"pdf": reference}, 201

    def extract_metadata(self, payload: object):
        try:
            reference = _pdf_reference(payload)
            metadata = self.facade.extract_metadata(reference)
        except ValueError as error:
            return {"error": str(error)}, 400
        return metadata.to_dict(), 200

    def submit_paper(self, payload: object):
        try:
            create = CreatePaper.from_payload(payload)
            paper = self.facade.submit(create)
        except ValueError as error:
            return {"error": str(error)}, 400
        except IntegrityError:
            return {"error": "userId must reference an existing user"}, 422
        except SQLAlchemyError:
            current_app.logger.warning("Paper submission failed: database unavailable")
            return {"error": "database unavailable"}, 503
        return _paper_to_dict(paper), 201

    def get_paper(self, paper_id: str):
        try:
            paper = self.facade.find_paper(paper_id)
        except SQLAlchemyError:
            current_app.logger.warning("Paper lookup failed: database unavailable")
            return {"error": "database unavailable"}, 503
        if paper is None:
            return {"error": "paper not found"}, 404
        return _paper_to_dict(paper), 200

    def update_metadata(self, paper_id: str, payload: object):
        try:
            changes = parse_update_payload(payload)
            paper = self.facade.update_metadata(paper_id, changes)
        except ValueError as error:
            return {"error": str(error)}, 400
        except SQLAlchemyError:
            current_app.logger.warning("Paper update failed: database unavailable")
            return {"error": "database unavailable"}, 503
        if paper is None:
            return {"error": "paper not found"}, 404
        return _paper_to_dict(paper), 200


def _pdf_reference(payload: object) -> str:
    if not isinstance(payload, dict):
        raise PaperValidationError("request body must be a JSON object")
    unknown = sorted(set(payload) - {"pdf"})
    if unknown:
        raise PaperValidationError(f"unknown field(s): {', '.join(unknown)}")
    reference = payload.get("pdf")
    if not isinstance(reference, str) or not reference.strip():
        raise PaperValidationError("pdf is required")
    return reference.strip()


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
