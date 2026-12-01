from datetime import UTC, datetime
from uuid import uuid4

from flask import Blueprint, current_app, g, request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import login_required, role_service
from app.auth.rbac import ROLE_CHAIR
from app.db import get_engine
from app.errors import (
    Conflict, NotFound, ServiceUnavailable, ValidationError, with_error_reference,
)
from app.models import (
    Conference, ConferenceDeadlineAudit, DecisionAudit, DecisionPaperRevision, Paper, Role, Submission, User,
)

bp = Blueprint("conferences", __name__, url_prefix="/api/conferences")
MAX_DEADLINE_REQUEST_BYTES = 4 * 1024


@bp.get("")
@login_required
def list_conferences():
    for_submission = request.args.get("view") == "submission"
    user_id = g.claims["sub"]

    with Session(get_engine()) as session:
        # The chair role lives in the database (Roles / UsersRoles), not in the Keycloak token.
        is_chair = not for_submission and role_service.user_has_role(session, user_id, ROLE_CHAIR)
        chair_id = user_id if is_chair else None

        query = (
            select(Conference)
            .where(Conference.user_id.is_not(None))
            .order_by(Conference.deadline, Conference.title, Conference.id)
        )
        if chair_id is not None:
            query = query.where(Conference.user_id == chair_id)

        conferences = session.scalars(query)
        return {
            "conferences": [_conference_summary(conference, chair_id) for conference in conferences],
            # Every logged-in user may create a conference; creating one makes them its chair.
            "canCreate": not for_submission,
        }, 200, {"Cache-Control": "private, no-store"}


@bp.post("")
@login_required
def create_conference():
    # Any logged-in user may create a conference; doing so makes them its chair.
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return {"error": "Provide the conference details as a JSON object."}, 400

    errors: dict[str, str] = {}
    now = datetime.now(UTC).replace(tzinfo=None)
    name = _required_text(payload, "name", errors)
    description = _required_text(payload, "description", errors)
    submission_deadline = _deadline(payload, "submissionDeadline", errors, after=now)
    review_deadline = _deadline(payload, "reviewDeadline", errors, after=now)
    _validate_deadline_order(submission_deadline, review_deadline, errors)
    if errors or submission_deadline is None or review_deadline is None:
        return {"error": "Check the highlighted fields.", "fields": errors}, 400

    claims = g.claims
    chair_id = claims["sub"]
    with Session(get_engine()) as session, session.begin():
        # assign_role() expects the role's id, not its name, so look the id up first.
        chair_role_id = session.scalar(select(Role.id).where(Role.role == ROLE_CHAIR))
        if chair_role_id is None:
            current_app.logger.error("The %r role is missing from the Roles table.", ROLE_CHAIR)
            return {"error": "Could not create the conference. Please try again later."}, 503

        if not _ensure_chair_profile(session, claims, now):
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
        # Same transaction: the conference and the chair role are saved together or not at all.
        role_service.assign_role(session, chair_id, chair_role_id)
        result = _conference_summary(conference, chair_id)

    return {"conference": result}, 201


@bp.patch("/<conference_id>/deadlines")
@with_error_reference
@login_required
@role_service.require_chair()
def update_conference_deadlines(conference_id: str):
    claims = g.claims

    request_limit = request.max_content_length
    if request_limit is None or request_limit > MAX_DEADLINE_REQUEST_BYTES:
        request.max_content_length = MAX_DEADLINE_REQUEST_BYTES
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not payload or payload.keys() - {"submissionDeadline", "reviewDeadline"}:
        raise ValidationError("Provide submissionDeadline, reviewDeadline, or both.")

    chair_id = claims["sub"]
    try:
        with Session(get_engine()) as session, session.begin():
            conference = session.scalar(
                select(Conference)
                .where(Conference.id == conference_id, Conference.user_id == chair_id)
                .with_for_update()
            )
            if conference is None:
                raise NotFound("Conference not found.")

            _save_deadlines(session, conference, chair_id, payload)
            result = _conference_summary(conference, chair_id)
        return {"conference": result}, 200, {"Cache-Control": "private, no-store"}
    except SQLAlchemyError:
        raise ServiceUnavailable("Could not save the deadlines. Please retry.") from None


def _save_deadlines(session: Session, conference: Conference, chair_id: str, payload: dict) -> None:
    errors: dict[str, str] = {}
    submission = conference.deadline
    review = conference.review_deadline
    if "submissionDeadline" in payload:
        submission = _deadline(payload, "submissionDeadline", errors)
    if "reviewDeadline" in payload:
        review = _deadline(payload, "reviewDeadline", errors)
    _validate_deadline_order(submission, review, errors)
    if errors or submission is None or review is None:
        raise ValidationError("Check the highlighted fields.", fields=errors)

    if (submission, review) == (conference.deadline, conference.review_deadline):
        return
    now = datetime.now(UTC).replace(tzinfo=None)
    conference.deadline = submission
    conference.review_deadline = review
    conference.updated_at = now
    session.add(ConferenceDeadlineAudit(
        id=str(uuid4()),
        conference_id=conference.id,
        actor_id=chair_id,
        action="deadlines_updated",
        created_at=now,
    ))


@bp.get("/<conference_id>/submissions")
@login_required
@role_service.require_chair()
def list_conference_submissions(conference_id: str):
    claims = g.claims

    with Session(get_engine()) as session:
        rows = session.execute(
            select(
                Conference.title.label("conference_name"), Submission.id.label("submission_id"),
                Paper.title.label("paper_title"), Paper.metadata_version.label("paper_version"),
                User.firstname, User.lastname, Submission.status, Submission.decision_released_at,
                DecisionPaperRevision.title.label("recorded_title"),
                DecisionPaperRevision.paper_version.label("recorded_version"),
            )
            .select_from(Conference)
            .outerjoin(Submission, Submission.conference_id == Conference.id)
            .outerjoin(Paper, Paper.id == Submission.paper_id)
            .outerjoin(User, User.id == Submission.user_id)
            .outerjoin(DecisionPaperRevision, DecisionPaperRevision.id == Submission.decision_revision_id)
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
                "paperVersion": row.paper_version,
                **({"recordedPaper": {"title": row.recorded_title, "version": row.recorded_version}}
                   if row.recorded_version is not None else {}),
                "authorName": f"{row.firstname} {row.lastname}".strip(),
                "status": row.status,
                **({"decisionReleasedAt": _utc_string(row.decision_released_at)}
                   if row.decision_released_at is not None else {}),
            }
            for row in rows if row.submission_id is not None
        ],
    }, 200, {"Cache-Control": "private, no-store"}


@bp.put("/<conference_id>/submissions/<submission_id>/decision")
@with_error_reference
@login_required
@role_service.require_chair()
def record_decision(conference_id: str, submission_id: str):
    """US-09: only the owning chair may record an unreleased decision."""
    claims = g.claims
    payload = request.get_json(silent=True)
    decision = payload.get("decision") if isinstance(payload, dict) else None
    if decision not in ("accepted", "rejected"):
        raise ValidationError("Select Accepted or Rejected.")
    version = payload.get("paperVersion") if isinstance(payload, dict) else None
    if not isinstance(version, str) or not 1 <= len(version) <= 255:
        raise ValidationError("A paper version is required. Refresh the submission list and try again.")

    try:
        with Session(get_engine()) as session, session.begin():
            # Lock both rows so ownership and submission status cannot change during the save.
            submission = session.scalar(
                select(Submission).join(Conference, Conference.id == Submission.conference_id)
                .where(Conference.id == conference_id, Conference.user_id == claims["sub"],
                       Submission.id == submission_id).with_for_update()
            )
            if submission is None:
                raise NotFound("Submission not found.")
            if submission.status == "withdrawn":
                raise Conflict("Withdrawn submissions cannot receive a decision.")
            if submission.decision_released_at is not None:
                raise Conflict("Released decisions cannot be changed.")
            revision = _record_reviewed_decision(session, submission, claims["sub"], decision, version)
            result = {
                "id": submission.id,
                "status": submission.status,
                "recordedPaper": {"title": revision.title, "version": revision.paper_version},
            }
        return {"submission": result}, 200, {"Cache-Control": "private, no-store"}
    except SQLAlchemyError:
        raise ServiceUnavailable("Could not save the decision. Please retry.") from None


def _record_reviewed_decision(
    session: Session, submission: Submission, actor_id: str, decision: str, version: str,
) -> DecisionPaperRevision:
    if submission.status == decision and submission.decision_revision_id is not None:
        recorded = session.get(DecisionPaperRevision, submission.decision_revision_id)
        if recorded is not None and recorded.paper_version == version:
            return recorded

    # Author metadata UPDATEs take this lock too, serializing edits with the version check.
    paper = session.get(Paper, submission.paper_id, with_for_update=True)
    if paper is None:
        raise NotFound("Submission paper not found.")
    if paper.metadata_version != version:
        raise Conflict("The paper changed. Refresh the submission list before recording a decision.")

    now = datetime.now(UTC).replace(tzinfo=None)
    revision = DecisionPaperRevision(
        id=str(uuid4()),
        paper_version=paper.metadata_version,
        pdf=paper.pdf,
        title=paper.title,
        authors=paper.authors,
        abstract=paper.abstract,
        summary=paper.summary,
        conclusion=paper.conclusion,
    )
    session.add(revision)
    session.flush()
    submission.status = decision
    submission.updated_at = now
    submission.decision_revision_id = revision.id
    session.add(DecisionAudit(
        id=str(uuid4()),
        actor_id=actor_id,
        submission_id=submission.id,
        action=decision,
        created_at=now,
        paper_revision_id=revision.id,
    ))
    return revision


def _ensure_chair_profile(session: Session, claims: dict, now: datetime) -> bool:
    subject = claims["sub"]
    if session.get(User, subject) is not None:
        return True

    firstname = _profile_value(claims.get("given_name"))
    lastname = _profile_value(claims.get("family_name"))
    email = _profile_value(claims.get("email"))
    if not (firstname and lastname and email):
        return False

    # Ignore a duplicate insert if concurrent requests initialize the same chair profile.
    session.execute(
        insert(User).values(
            id=subject, firstname=firstname, lastname=lastname, email=email,
            created_at=now, updated_at=now,
        ).on_conflict_do_nothing(index_elements=[User.id])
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


def _deadline(
    payload: dict, field: str, errors: dict[str, str], *, after: datetime | None = None,
) -> datetime | None:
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
    if after is not None and deadline <= after:
        errors[field] = "The deadline must be in the future."
        return None
    return deadline


def _validate_deadline_order(
    submission: datetime | None, review: datetime | None, errors: dict[str, str],
) -> None:
    if review is None:
        errors.setdefault("reviewDeadline", "Enter a deadline.")
    elif submission is not None and review <= submission:
        errors["reviewDeadline"] = "The review deadline must be later than the submission deadline."


def _conference_summary(conference: Conference, chair_id: str | None) -> dict[str, str | bool | None]:
    summary: dict[str, str | bool | None] = {
        "id": conference.id,
        "name": conference.title,
        "description": conference.description,
        "submissionDeadline": _utc_string(conference.deadline),
    }
    if chair_id is not None and conference.user_id == chair_id:
        summary["canViewSubmissions"] = True
        review = conference.review_deadline
        summary["reviewDeadline"] = _utc_string(review) if review is not None else None
    return summary


def _utc_string(value: datetime) -> str:
    return value.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")