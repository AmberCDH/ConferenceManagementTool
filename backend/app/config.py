import os
from pathlib import Path

from sqlalchemy import URL


def database_url() -> URL | str:
    """Build the URL safely, including passwords with special characters."""
    if url := os.environ.get("DATABASE_URL"):
        return url
    return URL.create(
        "postgresql+psycopg",
        username=os.environ.get("POSTGRES_USER", "cmt"),
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.environ.get("DB_HOST", "db"),
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("POSTGRES_DB", "cmt"),
    )


def settings() -> dict:
    return {
        "DATABASE_URL": database_url(),
        "UPLOAD_DIR": Path(os.environ.get("UPLOAD_DIR", "/data/papers")),
        "KEYCLOAK_ISSUER": os.environ.get("KEYCLOAK_ISSUER", "http://localhost:8080/realms/cmt"),
        "KEYCLOAK_JWKS_URL": os.environ.get(
            "KEYCLOAK_JWKS_URL",
            "http://keycloak:8080/realms/cmt/protocol/openid-connect/certs",
        ),
        "KEYCLOAK_CLIENT_ID": os.environ.get("KEYCLOAK_CLIENT_ID", "frontend"),
        # Comma-separated client IDs allowed to call the API. bruno-local is local-only.
        "KEYCLOAK_ALLOWED_CLIENTS": os.environ.get(
            "KEYCLOAK_ALLOWED_CLIENTS", "frontend,bruno-local",
        ),
        "OLLAMA_BASE_URL": os.environ.get("OLLAMA_BASE_URL", ""),
        "OLLAMA_MODEL": os.environ.get("OLLAMA_MODEL", ""),
        "OLLAMA_TIMEOUT": float(os.environ.get("OLLAMA_TIMEOUT", "300")),
    }
