"""Security screening for input fields, PDF content, and AI prompt injection."""

import re

from app.errors import ValidationError

MALICIOUS_PDF_MESSAGE = "the PDF contains potentially malicious content"

# HTML / XSS / script tags, inline event handlers, and executable URI schemes
_SCRIPT_OR_HTML_RE = re.compile(
    r"(?is)"
    r"<(?:script|iframe|object|embed|svg|img|style|link|meta|form|input|button|math)\b[^<>]*>"
    r"|</\s*(?:script|iframe|object|embed|svg|img|style|link|meta|form|input|button|math)\s*>"
    r"|(?:\bon(?:error|load|click|mouseover|focus|blur|submit|change|keydown|keyup)\s*=\s*(?:['\"]|[a-zA-Z_$][\w.]*\s*\())"
    r"|(?:(?:javascript|vbscript|data\s*:\s*text/html)\s*:)",
)

# URLs in plain-text metadata fields
_URL_RE = re.compile(
    r"(?i)\b(?:https?://|ftp://|www\.)\S+",
)

# High-confidence SQL injection patterns (avoids false positives on normal prose)
_SQL_INJECTION_RE = re.compile(
    r"(?is)"
    r"(?:\bunion\s+(?:all\s+)?select\b\s+(?:[\w*,]+\s+){1,6}?from\b)"
    r"|(?:\bselect\b[^;\n]{1,120}?\bfrom\b[^;\n]{1,120}?(?:;\s*(?:drop|delete|insert|update|alter|truncate)\b|\bwhere\b[^;\n]{1,80}?(?:['\"]?\d+['\"]?\s*=\s*['\"]?\d+['\"]?|;\s*--)))"
    r"|(?:;\s*(?:drop|delete|truncate|alter|insert|update)\s+(?:table|from|into|database)\b)"
    r"|(?:\b(?:drop|truncate)\s+table\b\s+\w+\s*(?:;|--))"
    r"|(?:\b(?:or|and)\s+['\"]\d+['\"]\s*=\s*['\"]\d+['\"])"
    r"|(?:['\"];\s*--)",
)

# Prompt injection / instruction override patterns
_PROMPT_INJECTION_RE = re.compile(
    r"(?is)"
    r"(?:\b(?:ignore|disregard|forget)\s+(?:all\s+)?(?:previous|prior|above|system)\s+(?:instructions|prompts|rules|directives)\b)"
    r"|(?:\byou\s+are\s+now\s+in\s+developer\s+mode\b)"
    r"|(?:<\|im_start\|>|<\|im_end\|>|\[INST\]|\[/INST\]|<<SYS>>|<</SYS>>)",
)

# Dangerous active PDF dictionary keys in raw PDF bytes (excludes benign viewer navigation like /OpenAction or /AA)
_ACTIVE_PDF_OBJECT_RE = re.compile(
    rb"/(?:JavaScript|Launch|SubmitForm|ImportData)(?=[\s/<(\[])"
    rb"|/JS\s*(?:\(|<[0-9A-Fa-f]|\d+\s+\d+\s+R\b)",
)


def screen_input_field(value: str, field_name: str) -> None:
    """Reject scripts, HTML tags, URLs, SQL injection, and prompt injection in metadata fields."""
    if _SCRIPT_OR_HTML_RE.search(value):
        raise ValidationError(f"{field_name} contains potentially malicious content")
    if _URL_RE.search(value):
        raise ValidationError(f"{field_name} must not contain URLs")
    if _SQL_INJECTION_RE.search(value) or _PROMPT_INJECTION_RE.search(value):
        raise ValidationError(f"{field_name} contains potentially malicious content")


def screen_pdf_bytes(data: bytes) -> None:
    """Reject uploaded PDFs that contain active executable PDF objects."""
    if _ACTIVE_PDF_OBJECT_RE.search(data):
        raise ValidationError(MALICIOUS_PDF_MESSAGE)


def screen_pdf_text(text: str | None) -> None:
    """Reject extracted PDF text or metadata containing SQL queries, scripts, or prompt injection."""
    if not text:
        return
    if (
        _SQL_INJECTION_RE.search(text)
        or _SCRIPT_OR_HTML_RE.search(text)
        or _PROMPT_INJECTION_RE.search(text)
    ):
        raise ValidationError(MALICIOUS_PDF_MESSAGE)


def is_safe_ai_field(value: str | None) -> bool:
    """Return True if an AI-extracted field is free of scripts, URLs, and SQL/prompt injection."""
    if not value:
        return True
    return not (
        _SCRIPT_OR_HTML_RE.search(value)
        or _URL_RE.search(value)
        or _SQL_INJECTION_RE.search(value)
        or _PROMPT_INJECTION_RE.search(value)
    )
