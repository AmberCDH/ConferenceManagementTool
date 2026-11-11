from flask import Blueprint, current_app
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db import get_engine

bp = Blueprint("health", __name__, url_prefix="/api")


@bp.get("/health")
def health():
    return {"status": "ok"}


@bp.get("/ready")
def ready():
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        # Do not log connection strings or database exception details.
        current_app.logger.warning("Database readiness check failed")
        return {"status": "unavailable"}, 503
    return {"status": "ok"}
