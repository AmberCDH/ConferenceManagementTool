from datetime import UTC, datetime
from uuid import uuid4

from flask import Blueprint, g, request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Conference, User

bp = Blueprint("conferences", __name__, url_prefix="/api/conferences")


@bp.before_request
def check_conference_identity():
    # TODO(auth): run the shared login verifier here for both routes and remove
    # the anonymous return. The verifier populates Flask's g.claims.
    claims = g.get("claims")
    if claims is None:
        return None
    subject = claims.get("sub") if isinstance(claims, dict) else None
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 255:
        return {"error": "Log in to view or create conferences."}, 401


@bp.get("")
def list_conferences():
    with Session(get_engine()) as session:
        conferences = session.scalars(
            select(Conference).order_by(Conference.deadline, Conference.title, Conference.id)
        )
        return {
            "conferences": [_conference_summary(conference) for conference in conferences],
            "canCreate": _can_create_conference(),
        }


@bp.post("")
def create_conference():
    if not _can_create_conference():
        return {"error": "Only chairs can create a conference."}, 403

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return {"error": "Provide the conference details as a JSON object."}, 400

    errors: dict[str, str] = {}
    now = datetime.now(UTC).replace(tzinfo=None)
    name = _required_text(payload, "name", errors)
    description = _required_text(payload, "description", errors)
    submission_deadline = _deadline(payload, "submissionDeadline", now, errors)
    review_deadline = _deadline(payload, "reviewDeadline", now, errors)
    if submission_deadline and review_deadline and review_deadline <= submission_deadline:
        errors["reviewDeadline"] = "The review deadline must be later than the submission deadline."
    if errors:
        return {"error": "Check the highlighted fields.", "fields": errors}, 400

    claims = g.get("claims")
    chair_id = claims["sub"] if claims is not None else None
    with Session(get_engine()) as session, session.begin():
        if claims is not None and not _ensure_chair_profile(session, claims, now):
            return {"error": "Complete your first name, last name and email before creating a conference."}, 422

        conference = Conference(
            id=str(uuid4()),
            user_id=chair_id,
            title=name,
            description=description,
            deadline=submission_deadline,
            review_deadline=review_deadline,
            created_at=now,
            updated_at=now,
        )
        session.add(conference)
        result = _conference_summary(conference)
        result["reviewDeadline"] = _utc_string(conference.review_deadline)

    return {"conference": result}, 201


def _can_create_conference() -> bool:
    claims = g.get("claims")
    # TODO(auth): require a verified Chair once the login verifier is wired in.
    if claims is None:
        return True
    realm_access = claims.get("realm_access")
    roles = realm_access.get("roles") if isinstance(realm_access, dict) else None
    return isinstance(roles, list) and "chair" in roles


def _ensure_chair_profile(session: Session, claims: dict, now: datetime) -> bool:
    subject = claims["sub"]
    if session.get(User, subject) is not None:
        return True

    firstname = _profile_value(claims.get("given_name"))
    lastname = _profile_value(claims.get("family_name"))
    email = _profile_value(claims.get("email"))
    if not (firstname and lastname and email):
        return False

    # Two requests from a new chair can initialize the same application profile.
    session.execute(
        insert(User.__table__).values({
            "ID": subject, "firstname": firstname, "lastname": lastname, "email": email,
            "createdAt": now, "updatedAt": now,
        }).on_conflict_do_nothing(index_elements=[User.__table__.c.ID])
    )
    return True


def _profile_value(value: object) -> str:
    if not isinstance(value, str) or "\x00" in value:
        return ""
    value = value.strip()
    return value if len(value) <= 255 else ""


def _required_text(payload: dict, field: str, errors: dict[str, str]) -> str:
    raw = payload.get(field)
    value = raw.strip() if isinstance(raw, str) else ""
    if not value:
        errors[field] = "This field is required."
    elif len(value) > 255:
        errors[field] = "Use at most 255 characters."
    elif "\x00" in value or any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        errors[field] = "This field contains an invalid character."
    return value


def _deadline(payload: dict, field: str, now: datetime, errors: dict[str, str]) -> datetime | None:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        errors[field] = "Enter a deadline."
        return None
    try:
        timestamp = datetime.fromisoformat(value.strip())
        if timestamp.utcoffset() is None:
            raise ValueError("Missing time zone")
        # Keep the existing timestamp columns and store UTC consistently.
        deadline = timestamp.astimezone(UTC).replace(tzinfo=None)
    except (ValueError, OverflowError):
        errors[field] = "Enter a valid date and time with a time zone."
        return None
    if deadline <= now:
        errors[field] = "The deadline must be in the future."
        return None
    return deadline


def _conference_summary(conference: Conference) -> dict[str, str]:
    return {
        "id": conference.id,
        "name": conference.title,
        "description": conference.description,
        "submissionDeadline": _utc_string(conference.deadline),
    }


def _utc_string(value: datetime) -> str:
    return value.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")
