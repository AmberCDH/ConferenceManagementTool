"""Typed API failures and the class that serializes every failure as JSON."""

from functools import wraps
from uuid import uuid4

from flask import Flask, g
from sqlalchemy.exc import DataError, IntegrityError, SQLAlchemyError
from werkzeug.exceptions import HTTPException

DATABASE_UNAVAILABLE = "database unavailable"
INVALID_DATA = "the request contains invalid data"
REQUEST_REJECTED = "the request could not be processed"


class ApiError(Exception):
    """A failure whose message is safe to return to the client."""

    status_code = 400

    def __init__(self, message: str, *, fields: dict[str, str] | None = None):
        super().__init__(message)
        self.message = message
        self.fields = fields


class ValidationError(ApiError):
    status_code = 400


class Unauthorized(ApiError):
    status_code = 401

    def __init__(self, message: str = "Unauthorized"):
        super().__init__(message)


class Forbidden(ApiError):
    status_code = 403


class NotFound(ApiError):
    status_code = 404


class Conflict(ApiError):
    status_code = 409


class UnprocessableEntity(ApiError):
    status_code = 422


class ServerError(ApiError):
    status_code = 500


class ServiceUnavailable(ApiError):
    status_code = 503


def with_error_reference(view):
    """Enable correlation IDs for routes that expose them in the JSON contract."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        g.include_error_reference = True
        return view(*args, **kwargs)

    return wrapped


class ErrorHandler:
    """Owns the JSON error contract and the mapping from exceptions to responses."""

    def __init__(self, app: Flask):
        self.app = app
        app.register_error_handler(ApiError, self._api_error)
        app.register_error_handler(IntegrityError, self._integrity_error)
        app.register_error_handler(DataError, self._data_error)
        app.register_error_handler(SQLAlchemyError, self._database_error)
        app.register_error_handler(HTTPException, self._http_error)

    def _api_error(self, error: ApiError):
        body: dict[str, str | dict[str, str]] = dict(self._body(error.message, error.status_code))
        if error.fields:
            body["fields"] = error.fields
        return body, error.status_code

    def _integrity_error(self, error: IntegrityError):
        self.app.logger.warning(
            "Request violated database constraint %s", _constraint(error) or "unknown",
        )
        return {"error": REQUEST_REJECTED}, 422

    def _data_error(self, error: DataError):
        self.app.logger.warning("Database rejected request data")
        return {"error": INVALID_DATA}, 400

    def _database_error(self, error: SQLAlchemyError):
        self.app.logger.warning("Database request failed: database unavailable")
        return {"error": DATABASE_UNAVAILABLE}, 503

    def _http_error(self, error: HTTPException):
        response = error.get_response()
        response.data = self.app.json.dumps(self._body(error.name, response.status_code))
        response.content_type = "application/json"
        return response


    def _body(self, message: str, status: int) -> dict[str, str]:
        body = {"error": message}
        if g.get("include_error_reference"):
            reference = str(uuid4())
            self.app.logger.warning("API request failed status=%s reference_id=%s", status, reference)
            body["referenceId"] = reference
        return body


def _constraint(error: IntegrityError) -> str | None:
    """The violated constraint name when the database driver exposes it."""
    diag = getattr(error.orig, "diag", None)
    return getattr(diag, "constraint_name", None)
