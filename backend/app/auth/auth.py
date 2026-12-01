from functools import lru_cache, wraps

import jwt
from flask import current_app, g, request
from jwt import PyJWKClient

from app.errors import Unauthorized


@lru_cache
def _jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(url)


def login_required(view):
    """Validate a bearer token's signature, issuer, expiry, subject, and authorized party.

    The signature must use RS256 and the ``azp`` claim must be allowed.
    Audience (``aud``) validation is disabled.
    """

    @wraps(view)
    def wrapper(*args, **kwargs):
        config = current_app.config
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            raise Unauthorized()
        token = header[len("Bearer "):]
        try:
            key = _jwks_client(config["KEYCLOAK_JWKS_URL"]).get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                issuer=config["KEYCLOAK_ISSUER"],
                options={"require": ["exp", "iss", "sub"], "verify_aud": False},
            )
        except jwt.PyJWTError as error:
            current_app.logger.warning("Token rejected: %s", error)
            raise Unauthorized() from error
        allowed = config.get(
            "KEYCLOAK_ALLOWED_CLIENTS", config["KEYCLOAK_CLIENT_ID"],
        )
        allowed_clients = {
            client.strip() for client in allowed.split(",") if client.strip()
        }
        if claims.get("azp") not in allowed_clients:
            raise Unauthorized()
        g.claims = claims
        return view(*args, **kwargs)

    return wrapper
