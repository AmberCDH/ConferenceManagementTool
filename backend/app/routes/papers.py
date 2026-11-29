"""Authenticated paper API routes exposed as a Flask blueprint."""

from pathlib import Path

from flask import Blueprint, current_app, g, request

from app.auth import login_required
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
@login_required
def upload_pdf():
    # Bind the upload to the authenticated subject, not a client-supplied identity.
    return _controller().upload_pdf(request.files.get("pdf"), g.claims["sub"])


@bp.post("/extract-metadata")
@login_required
def extract_metadata():
    # TODO(auth): resolve assigned submissions before allowing reviewer extraction.
    return _controller().extract_metadata(request.get_json(silent=True), g.claims["sub"])


@bp.post("")
@login_required
def submit_paper():
    # Derive the author from the verified claims, not the request body.
    return _controller().submit_paper(request.get_json(silent=True), g.claims)


@bp.get("/<paper_id>")
@login_required
def get_paper(paper_id: str):
    # TODO(auth): allow assigned reviewers after enforcing assignment server-side.
    return _controller().get_paper(paper_id, g.claims["sub"])


@bp.patch("/<paper_id>")
@login_required
def update_metadata(paper_id: str):
    return _controller().update_metadata(
        paper_id, request.get_json(silent=True), g.claims["sub"],
    )
