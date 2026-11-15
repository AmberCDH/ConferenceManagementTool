from flask import Blueprint

bp = Blueprint("conferences", __name__, url_prefix="/api/conferences")


@bp.get("")
def list_conferences():
    """Return an example for the frontend until conference listing is implemented."""
    return {
        "conferences": [
            {
                "id": 1,
                "name": "Example Conference",
                "description": "A sample academic conference.",
            },
        ],
    }
