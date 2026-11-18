"""paperRoutes from the class diagram, exposed as a Flask blueprint."""

from pathlib import Path

from flask import Blueprint, current_app, request

from app.controllers.paper_controller import PaperController
from app.repositories.paper_repository import PaperRepository
from app.services.ai_extraction_service import AIExtractionService
from app.services.ollama_adapter import DEFAULT_OLLAMA_TIMEOUT, OllamaAdapter
from app.services.paper_service import PaperService
from app.services.submission_facade import SubmissionFacade

bp = Blueprint("papers", __name__, url_prefix="/api/papers")


def _controller() -> PaperController:
    ollama_url = str(current_app.config.get("OLLAMA_BASE_URL") or "").strip()
    ollama_model = str(current_app.config.get("OLLAMA_MODEL") or "").strip()
    ai_service = None
    if ollama_url and ollama_model:
        adapter = OllamaAdapter(
            base_url=ollama_url,
            model=ollama_model,
            timeout=float(current_app.config.get("OLLAMA_TIMEOUT") or DEFAULT_OLLAMA_TIMEOUT),
        )
        ai_service = AIExtractionService(adapter)

    facade = SubmissionFacade(
        upload_dir=Path(current_app.config["UPLOAD_DIR"]),
        paper_service=PaperService(PaperRepository()),
        ai_extraction_service=ai_service,
    )
    return PaperController(facade)


@bp.post("/pdf")
def upload_pdf():
    # TODO(auth): take the uploader from the session instead of the multipart form.
    return _controller().upload_pdf(request.files.get("pdf"), request.form.get("userId"))


@bp.post("/extract-metadata")
def extract_metadata():
    # TODO(auth): take the requester from the session and allow assigned reviewers.
    return _controller().extract_metadata(request.get_json(silent=True))


@bp.post("")
def submit_paper():
    # TODO(auth): set CreatePaper.userId from the session, never from the body.
    return _controller().submit_paper(request.get_json(silent=True))


@bp.get("/<paper_id>")
def get_paper(paper_id: str):
    # TODO(auth): allow the author and assigned reviewers only.
    return _controller().get_paper(paper_id)


@bp.patch("/<paper_id>")
def update_metadata(paper_id: str):
    # TODO(auth): require the session user to equal paper.userId before editing.
    return _controller().update_metadata(paper_id, request.get_json(silent=True))
