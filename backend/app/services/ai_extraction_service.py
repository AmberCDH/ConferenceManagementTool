"""AI-driven paper metadata extraction backed by an Ollama adapter."""

import unicodedata

from app.models.paper import DIRECTION_CONTROLS, ExtractedMetadata, MAX_AUTHORS, MAX_TITLE
from app.services.ollama_adapter import OllamaAdapter

_MAX_PROMPT_TEXT = 24_000
_MAX_SECTION = 8_000

_SYSTEM_PROMPT = (
    "You extract academic paper metadata from raw PDF text. "
    "Respond only with a JSON object matching the requested schema. "
    "Use null for any field that cannot be determined from the text."
)

_METADATA_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "title": {"type": ["string", "null"]},
        "authors": {"type": ["string", "null"]},
        "abstract": {"type": ["string", "null"]},
        "summary": {"type": ["string", "null"]},
        "conclusion": {"type": ["string", "null"]},
    },
    "required": ["title", "authors", "abstract", "summary", "conclusion"],
}


class AIExtractionService:
    """Extracts structured paper metadata from raw text via OllamaAdapter."""

    def __init__(self, adapter: OllamaAdapter):
        self.adapter = adapter

    def extract_metadata(self, text: str) -> ExtractedMetadata:
        bounded = (text or "").strip()[:_MAX_PROMPT_TEXT]
        if not bounded:
            return ExtractedMetadata(
                title=None,
                authors=None,
                abstract=None,
                summary=None,
                conclusion=None,
            )

        prompt = (
            "Extract the following fields from the academic paper text below:\n"
            "- title: the paper title\n"
            "- authors: comma-separated author names\n"
            "- abstract: the paper's abstract\n"
            "- summary: the paper's summary section, or a concise 2-3 sentence summary of the paper\n"
            "- conclusion: the paper's conclusion section\n\n"
            f"Paper text:\n{bounded}"
        )
        data = self.adapter.generate_json(
            prompt,
            system=_SYSTEM_PROMPT,
            schema=_METADATA_SCHEMA,
        )
        return ExtractedMetadata(
            title=_clean_field(data.get("title"), MAX_TITLE),
            authors=_clean_field(data.get("authors"), MAX_AUTHORS),
            abstract=_clean_field(data.get("abstract"), _MAX_SECTION),
            summary=_clean_field(data.get("summary"), _MAX_SECTION),
            conclusion=_clean_field(data.get("conclusion"), _MAX_SECTION),
        )

    def extractMetadata(self, text: str) -> ExtractedMetadata:  # noqa: N802 - class diagram name
        return self.extract_metadata(text)


def _clean_field(value: object, max_length: int) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        value = ", ".join(str(item).strip() for item in value if str(item).strip())
    if not isinstance(value, str):
        return None
    filtered = "".join(
        char for char in value
        if char not in DIRECTION_CONTROLS and unicodedata.category(char) != "Cc"
    )
    cleaned = " ".join(filtered.split())
    if not cleaned:
        return None
    return cleaned[:max_length]
