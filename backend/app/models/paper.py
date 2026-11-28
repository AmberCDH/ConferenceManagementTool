"""Request entities from the paper submission class diagram."""

import unicodedata
from dataclasses import dataclass

from app.errors import ValidationError
from app.services.content_screening import screen_input_field

MAX_USER_ID = 255
MAX_CONFERENCE_ID = 255
MAX_PDF_REFERENCE = 255
MAX_TITLE = 255
MAX_DECISION = 255
MAX_AUTHORS = 2_000
MAX_LONG_TEXT = 50_000
MAX_UNKNOWN_FIELDS = 3
MAX_UNKNOWN_FIELD_LENGTH = 32

DIRECTION_CONTROLS = frozenset(
    "\u061c\u200e\u200f\u200b\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)

CREATE_FIELDS = frozenset({
    "pdf", "title", "abstract", "summary", "conclusion", "authors", "conferenceId",
})
UPDATE_FIELDS = frozenset({
    "title", "abstract", "summary", "conclusion", "authors",
})
MULTILINE_FIELDS = frozenset({"abstract", "summary", "conclusion"})


@dataclass(frozen=True, slots=True)
class CreatePaper:
    """Input entity for creating a paper."""

    user_id: str
    pdf: str
    title: str
    abstract: str
    authors: str
    summary: str | None = None
    conclusion: str | None = None
    conference_id: str | None = None

    @classmethod
    def from_payload(cls, payload: object, user_id: str) -> "CreatePaper":
        fields = allowed_fields(payload, CREATE_FIELDS)
        conference_id = _required(fields, "conferenceId", MAX_CONFERENCE_ID) if "conferenceId" in fields else None
        return cls(
            user_id=parse_user(user_id),
            pdf=_required(fields, "pdf", MAX_PDF_REFERENCE),
            title=_required(fields, "title", MAX_TITLE),
            abstract=_required(fields, "abstract", MAX_LONG_TEXT, multiline=True),
            authors=_required(fields, "authors", MAX_AUTHORS),
            summary=_optional(fields, "summary", MAX_LONG_TEXT, multiline=True),
            conclusion=_optional(fields, "conclusion", MAX_LONG_TEXT, multiline=True),
            conference_id=conference_id,
        )


@dataclass(frozen=True, slots=True)
class PaperMetadata:
    """Metadata extracted from an uploaded PDF."""

    title: str | None
    authors: str | None
    abstract: str | None
    summary: str | None
    conclusion: str | None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "title": self.title,
            "authors": self.authors,
            "abstract": self.abstract,
            "summary": self.summary,
            "conclusion": self.conclusion,
        }


def parse_user(value: object) -> str:
    """Validate the authenticated user's subject, never a client-supplied id."""
    return _required({"userId": value}, "userId", MAX_USER_ID)


def parse_update_payload(payload: object) -> dict[str, str | None]:
    """Validate a partial metadata update and return ORM attribute names."""
    fields = allowed_fields(payload, UPDATE_FIELDS)
    if not fields:
        raise ValidationError("at least one paper field is required")

    names = {
        "title": "title",
        "abstract": "abstract",
        "summary": "summary",
        "conclusion": "conclusion",
        "authors": "authors",
    }
    changes: dict[str, str | None] = {}
    for key in fields:
        parse = _required if key == "authors" else _optional
        changes[names[key]] = parse(
            fields, key, _max_length(key), multiline=key in MULTILINE_FIELDS,
        )
    return changes


def allowed_fields(payload: object, allowed: frozenset[str]) -> dict[str, object]:
    """Return the payload or reject unknown keys without echoing them unboundedly."""
    if not isinstance(payload, dict):
        raise ValidationError("request body must be a JSON object")
    unknown = set(payload) - allowed
    if unknown:
        raise ValidationError(_unknown_fields_message(unknown))
    return payload


def _unknown_fields_message(unknown: set[object]) -> str:
    shown = sorted(
        (_printable(str(name))[:MAX_UNKNOWN_FIELD_LENGTH] for name in unknown),
    )[:MAX_UNKNOWN_FIELDS]
    remaining = len(unknown) - len(shown)
    suffix = f" and {remaining} more" if remaining > 0 else ""
    return f"unknown field(s): {', '.join(shown)}{suffix}"


def _printable(name: str) -> str:
    return "".join(char for char in name if unicodedata.category(char)[0] != "C")


def _required(
    fields: dict[str, object], key: str, max_length: int, *, multiline: bool = False,
) -> str:
    value = _optional(fields, key, max_length, multiline=multiline)
    if value is None:
        raise ValidationError(f"{key} is required")
    return value


def _optional(
    fields: dict[str, object], key: str, max_length: int, *, multiline: bool = False,
) -> str | None:
    if key not in fields or fields[key] is None:
        return None
    value = fields[key]
    if not isinstance(value, str):
        raise ValidationError(f"{key} must be a string or null")
    value = value.strip()
    if not value:
        return None
    _reject_unsupported_characters(value, key, multiline=multiline)
    if len(value) > max_length:
        raise ValidationError(f"{key} must be at most {max_length} characters")
    if key in UPDATE_FIELDS:
        screen_input_field(value, key)
    return value


def _reject_unsupported_characters(value: str, key: str, *, multiline: bool) -> None:
    for char in value:
        if multiline and char in "\n\t":
            continue
        if char in DIRECTION_CONTROLS or unicodedata.category(char) in {"Cc", "Cs"}:
            raise ValidationError(f"{key} contains unsupported characters")


def _max_length(key: str) -> int:
    if key == "authors":
        return MAX_AUTHORS
    return MAX_LONG_TEXT
