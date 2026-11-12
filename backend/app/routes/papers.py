"""paperRoutes from the class diagram, exposed as a Flask blueprint."""

from pathlib import Path

from flask import Blueprint, current_app, request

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
def upload_pdf():
    return _controller().upload_pdf(request.files.get("pdf"))


@bp.post("/extract-metadata")
def extract_metadata():
    return _controller().extract_metadata(request.get_json(silent=True))


@bp.post("")
def submit_paper():
    return _controller().submit_paper(request.get_json(silent=True))


@bp.get("/<paper_id>")
def get_paper(paper_id: str):
    return _controller().get_paper(paper_id)


@bp.patch("/<paper_id>")
def update_metadata(paper_id: str):
    return _controller().update_metadata(paper_id, request.get_json(silent=True))
