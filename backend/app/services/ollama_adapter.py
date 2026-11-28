"""HTTP adapter for the Ollama generate API."""

import json
import socket
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_OLLAMA_TIMEOUT = 60.0


class OllamaError(RuntimeError):
    """Raised when Ollama is unreachable or returns an unexpected response."""


class OllamaTimeoutError(OllamaError):
    """Raised when an Ollama request exceeds the configured timeout."""


class OllamaAdapter:
    """Thin client around Ollama's /api/generate endpoint."""

    def __init__(
        self,
        base_url: str | None,
        model: str | None,
        timeout: float = DEFAULT_OLLAMA_TIMEOUT,
    ):
        self.base_url = (base_url or "").strip().rstrip("/")
        self.model = (model or "").strip()
        self.timeout = timeout

    def generate_json(
        self,
        prompt: str,
        *,
        system: str | None = None,
        schema: dict[str, object] | None = None,
    ) -> dict[str, object]:
        """Send a prompt to Ollama and parse the JSON response payload."""
        if not self.base_url:
            raise OllamaError("Ollama base URL is not configured")
        if not self.model:
            raise OllamaError("Ollama model is not configured")

        payload: dict[str, object] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "keep_alive": -1,
            "format": schema if schema is not None else "json",
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 1024},
        }
        if system:
            payload["system"] = system

        request = Request(
            f"{self.base_url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw_body = response.read().decode("utf-8")
        except (TimeoutError, socket.timeout) as error:
            raise OllamaTimeoutError("AI metadata extraction timed out") from error
        except URLError as error:
            if isinstance(error.reason, (TimeoutError, socket.timeout)):
                raise OllamaTimeoutError("AI metadata extraction timed out") from error
            raise OllamaError("could not reach Ollama") from error
        except (HTTPError, OSError, UnicodeDecodeError) as error:
            raise OllamaError("could not reach Ollama") from error

        try:
            envelope = json.loads(raw_body)
        except json.JSONDecodeError as error:
            raise OllamaError("invalid JSON envelope from Ollama") from error

        if not isinstance(envelope, dict):
            raise OllamaError("unexpected response envelope from Ollama")

        content = envelope.get("response")
        if not isinstance(content, str) or not content.strip():
            raise OllamaError("empty response from Ollama")

        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as error:
            raise OllamaError("Ollama did not return valid JSON content") from error

        if not isinstance(parsed, dict):
            raise OllamaError("Ollama JSON content must be an object")

        return parsed
