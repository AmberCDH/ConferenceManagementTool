"""paperRoutes from the class diagram, exposed as a Flask blueprint."""

from pathlib import Path

from flask import Blueprint, current_app, g, request

from app.auth import login_required
from app.controllers.paper_controller import PaperController
from app.repositories.paper_repository import PaperRepository
from app.services.paper_service import PaperService
from app.services.submission_facade import SubmissionFacade

bp = Blueprint("papers", __name__, url_prefix="/api/papers")


def _controller() -> PaperController:
    facade = SubmissionFacade(
        upload_dir=Path(current_app.config["UPLOAD_DIR"]),
        paper_service=PaperService(PaperRepository()),
    )
    return PaperController(facade)


@bp.post("/pdf")
@login_required
def upload_pdf():
    # The uploader is the authenticated subject, never a multipart form field.
    return _controller().upload_pdf(request.files.get("pdf"), g.claims["sub"])


@bp.post("/extract-metadata")
@login_required
def extract_metadata():
    # TODO(auth): allow assigned reviewers to extract metadata for their papers.
    return _controller().extract_metadata(request.get_json(silent=True), g.claims["sub"])


@bp.post("")
@login_required
def submit_paper():
    # The author is the authenticated subject, never a JSON field.
    return _controller().submit_paper(request.get_json(silent=True), g.claims)


@bp.get("/<paper_id>")
@login_required
def get_paper(paper_id: str):
    # TODO(auth): allow assigned reviewers as well as the author.
    return _controller().get_paper(paper_id, g.claims["sub"])


@bp.patch("/<paper_id>")
@login_required
def update_metadata(paper_id: str):
    return _controller().update_metadata(
        paper_id, request.get_json(silent=True), g.claims["sub"],
    )
