from datetime import UTC, datetime
from uuid import uuid4

from flask import Blueprint, g, request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Conference, Paper, Submission, User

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
    for_submission = request.args.get("view") == "submission"
    claims = g.get("claims")
    chair_id = None
    if not for_submission and claims is not None and _has_chair_role(claims):
        chair_id = claims["sub"]

    query = select(Conference).order_by(Conference.deadline, Conference.title, Conference.id)
    if chair_id is not None:
        query = query.where(Conference.user_id == chair_id)

    with Session(get_engine()) as session:
        conferences = session.scalars(query)
        return {
            "conferences": [_conference_summary(conference, chair_id) for conference in conferences],
            "canCreate": not for_submission and _can_create_conference(),
        }, 200, {"Cache-Control": "private, no-store"}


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
        result = _conference_summary(conference, chair_id)
        result["reviewDeadline"] = _utc_string(conference.review_deadline)

    return {"conference": result}, 201


@bp.get("/<conference_id>/submissions")
def list_conference_submissions(conference_id: str):
    # TODO(auth): apply the shared login verifier when the auth branch lands.
    claims = g.get("claims")
    if claims is None:
        return {"error": "Log in to view conference submissions."}, 401
    if not _has_chair_role(claims):
        return {"error": "Only chairs can view conference submissions."}, 403

    with Session(get_engine()) as session:
        rows = session.execute(
            select(
                Conference.title.label("conference_name"), Submission.id.label("submission_id"),
                Paper.title.label("paper_title"), User.firstname, User.lastname, Submission.status,
            )
            .select_from(Conference)
            .outerjoin(Submission, Submission.conference_id == Conference.id)
            .outerjoin(Paper, Paper.id == Submission.paper_id)
            .outerjoin(User, User.id == Submission.user_id)
            .where(Conference.id == conference_id, Conference.user_id == claims["sub"])
            .order_by(Submission.created_at.desc(), Submission.id)
        ).all()

    if not rows:
        return {"error": "Conference not found."}, 404

    return {
        "conference": {"id": conference_id, "name": rows[0].conference_name},
        "submissions": [
            {
                "id": row.submission_id,
                "paperTitle": row.paper_title,
                "authorName": f"{row.firstname} {row.lastname}".strip(),
                "status": row.status,
            }
            for row in rows if row.submission_id is not None
        ],
    }, 200, {"Cache-Control": "private, no-store"}


def _can_create_conference() -> bool:
    claims = g.get("claims")
    # TODO(auth): require a verified Chair once the login verifier is wired in.
    return claims is None or _has_chair_role(claims)


def _has_chair_role(claims: dict) -> bool:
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


def _conference_summary(conference: Conference, chair_id: str | None) -> dict[str, str | bool]:
    summary: dict[str, str | bool] = {
        "id": conference.id,
        "name": conference.title,
        "description": conference.description,
        "submissionDeadline": _utc_string(conference.deadline),
    }
    if chair_id is not None and conference.user_id == chair_id:
        summary["canViewSubmissions"] = True
    return summary


def _utc_string(value: datetime) -> str:
    return value.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")
