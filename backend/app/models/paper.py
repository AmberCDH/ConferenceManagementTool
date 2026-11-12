"""Request entities from the paper submission class diagram."""

from dataclasses import dataclass

MAX_USER_ID = 255
MAX_PDF_REFERENCE = 255
MAX_TITLE = 255
MAX_DECISION = 255
MAX_AUTHORS = 2_000
MAX_LONG_TEXT = 50_000

CREATE_FIELDS = frozenset({
    "userId", "pdf", "title", "abstract", "summary", "conclusion",
    "authors", "desicion",
})
UPDATE_FIELDS = frozenset({
    "title", "abstract", "summary", "conclusion", "authors", "desicion",
})


class PaperValidationError(ValueError):
    """Raised when a request does not match the paper API contract."""


@dataclass(frozen=True, slots=True)
class CreatePaper:
    """Input entity for creating a paper."""

    user_id: str
    pdf: str
    title: str
    abstract: str
    summary: str | None = None
    conclusion: str | None = None
    authors: str | None = None
    decision: str | None = None

    @classmethod
    def from_payload(cls, payload: object) -> "CreatePaper":
        fields = _payload(payload, CREATE_FIELDS)
        return cls(
            user_id=_required(fields, "userId", MAX_USER_ID),
            pdf=_required(fields, "pdf", MAX_PDF_REFERENCE),
            title=_required(fields, "title", MAX_TITLE),
            abstract=_required(fields, "abstract", MAX_LONG_TEXT),
            summary=_optional(fields, "summary", MAX_LONG_TEXT),
            conclusion=_optional(fields, "conclusion", MAX_LONG_TEXT),
            authors=_optional(fields, "authors", MAX_AUTHORS),
            decision=_optional(fields, "desicion", MAX_DECISION),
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


def parse_update_payload(payload: object) -> dict[str, str | None]:
    """Validate a partial metadata update and return ORM attribute names."""
    fields = _payload(payload, UPDATE_FIELDS)
    if not fields:
        raise PaperValidationError("at least one paper field is required")

    names = {
        "title": "title",
        "abstract": "abstract",
        "summary": "summary",
        "conclusion": "conclusion",
        "authors": "authors",
        "desicion": "decision",
    }
    changes: dict[str, str | None] = {}
    for key in fields:
        if key == "title":
            changes[names[key]] = _required(fields, key, MAX_TITLE)
        elif key == "abstract":
            changes[names[key]] = _required(fields, key, MAX_LONG_TEXT)
        else:
            changes[names[key]] = _optional(fields, key, _max_length(key))
    return changes


def _payload(payload: object, allowed: frozenset[str]) -> dict[str, object]:
    if not isinstance(payload, dict):
        raise PaperValidationError("request body must be a JSON object")
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise PaperValidationError(f"unknown field(s): {', '.join(unknown)}")
    return payload


def _required(fields: dict[str, object], key: str, max_length: int) -> str:
    value = _optional(fields, key, max_length)
    if value is None:
        raise PaperValidationError(f"{key} is required")
    return value


def _optional(fields: dict[str, object], key: str, max_length: int) -> str | None:
    if key not in fields or fields[key] is None:
        return None
    value = fields[key]
    if not isinstance(value, str):
        raise PaperValidationError(f"{key} must be a string or null")
    value = value.strip()
    if not value:
        return None
    if len(value) > max_length:
        raise PaperValidationError(f"{key} must be at most {max_length} characters")
    return value


def _max_length(key: str) -> int:
    if key == "desicion":
        return MAX_DECISION
    if key == "authors":
        return MAX_AUTHORS
    return MAX_LONG_TEXT
