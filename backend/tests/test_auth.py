"""Tests for Keycloak token validation (backend/app/auth/auth.py and /api/me).

The tests sign tokens with a throw-away RSA key and serve the matching
public key in place of Keycloak's JWKS endpoint, so the real signature,
issuer, expiry and key-lookup code runs unchanged.
"""

import json
import logging
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from flask import Flask, g
from jwt import PyJWKClient
from jwt.algorithms import RSAAlgorithm
from jwt.exceptions import PyJWKClientConnectionError

from app.auth import auth
from app.auth.auth import login_required
from app.config import settings
from app.errors import ErrorHandler
from app.routes.me import bp as me_bp

ISSUER = "http://localhost:8080/realms/cmt"
JWKS_URL = "http://keycloak:8080/realms/cmt/protocol/openid-connect/certs"
CLIENT_ID = "frontend"
KID = "test-key-1"
UNAUTHORIZED = {"error": "Unauthorized"}


# ---------------------------------------------------------------- helpers


def _new_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _pem(private_key):
    return private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def _jwks(private_key, kid=KID):
    """The JSON document Keycloak would serve for this key."""
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return {"keys": [jwk]}


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def assert_unauthorized(response):
    assert response.status_code == 401
    assert response.get_json() == UNAUTHORIZED


# --------------------------------------------------------------- fixtures


@pytest.fixture(scope="module")
def signing_key():
    """The key pair 'Keycloak' signs tokens with."""
    return _new_key()


@pytest.fixture(scope="module")
def other_key():
    """A second key pair, used for tokens Keycloak did not sign."""
    return _new_key()


@pytest.fixture(autouse=True)
def fresh_jwks_client():
    # auth.py caches one key-downloading client per URL; start every test clean.
    auth._jwks_client.cache_clear()


@pytest.fixture
def keycloak_keys(monkeypatch, signing_key):
    """Serve the test public key where the backend would download Keycloak's keys."""
    monkeypatch.setattr(PyJWKClient, "fetch_data", lambda self: _jwks(signing_key))


@pytest.fixture
def make_token(signing_key):
    """Build a signed token. Pass claim=None to leave a claim out."""

    def _make(*, key=None, kid=KID, **overrides):
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "sub": "user-123",
            "azp": CLIENT_ID,
            "iat": now,
            "exp": now + 300,
            "preferred_username": "alice",
            "email": "alice@example.com",
        }
        claims.update(overrides)
        claims = {name: value for name, value in claims.items() if value is not None}
        return jwt.encode(claims, _pem(key or signing_key), algorithm="RS256", headers={"kid": kid})

    return _make


@pytest.fixture
def client(keycloak_keys):
    """A small Flask app with one protected route plus the real /api/me route."""
    app = Flask(__name__)
    app.config.update(
        TESTING=True,
        KEYCLOAK_ISSUER=ISSUER,
        KEYCLOAK_JWKS_URL=JWKS_URL,
        KEYCLOAK_CLIENT_ID=CLIENT_ID,
    )

    @app.get("/protected")
    @login_required
    def protected():
        return {"sub": g.claims["sub"]}

    app.register_blueprint(me_bp)
    ErrorHandler(app)
    return app.test_client()


# ------------------------------------------------------ accepted requests


def test_valid_token_is_accepted(client, make_token):
    response = client.get("/protected", headers=_bearer(make_token()))

    assert response.status_code == 200
    assert response.get_json() == {"sub": "user-123"}


def test_key_rotation_is_picked_up(client, make_token, signing_key, other_key, monkeypatch):
    """Keycloak can rotate its signing keys; the backend must follow without a restart."""
    served = {"jwks": _jwks(signing_key, "kid-old")}
    monkeypatch.setattr(PyJWKClient, "fetch_data", lambda self: served["jwks"])

    old = make_token(key=signing_key, kid="kid-old")
    assert client.get("/protected", headers=_bearer(old)).status_code == 200

    served["jwks"] = _jwks(other_key, "kid-new")
    new = make_token(key=other_key, kid="kid-new")
    assert client.get("/protected", headers=_bearer(new)).status_code == 200


# ------------------------------------------------------ rejected requests


def test_missing_authorization_header_is_rejected(client):
    assert_unauthorized(client.get("/protected"))


@pytest.mark.parametrize("header", ["Basic dXNlcjpwYXNz", "Bearer", "Bearer ", "token abc", ""])
def test_malformed_authorization_header_is_rejected(client, header):
    assert_unauthorized(client.get("/protected", headers={"Authorization": header}))


def test_garbage_token_is_rejected(client):
    assert_unauthorized(client.get("/protected", headers=_bearer("not-a-jwt")))


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": 1},
        {"nbf": 4102444800},
        {"iss": "http://evil.example/realms/cmt"},
        {"iss": "http://localhost:8080/realms/master"},
        {"azp": "some-other-client"},
        {"exp": None},
        {"iss": None},
        {"sub": None},
        {"azp": None},
    ],
    ids=[
        "expired",
        "not-yet-valid",
        "foreign-issuer",
        "other-realm",
        "other-client",
        "no-exp",
        "no-iss",
        "no-sub",
        "no-azp",
    ],
)
def test_invalid_claims_are_rejected(client, make_token, overrides):
    assert_unauthorized(client.get("/protected", headers=_bearer(make_token(**overrides))))


def test_token_signed_by_another_key_is_rejected(client, make_token, other_key):
    forged = make_token(key=other_key)  # same kid, but not Keycloak's key

    assert_unauthorized(client.get("/protected", headers=_bearer(forged)))


def test_token_with_unknown_key_id_is_rejected(client, make_token):
    assert_unauthorized(client.get("/protected", headers=_bearer(make_token(kid="unknown"))))


def test_token_without_signature_is_rejected(client):
    now = int(time.time())
    claims = {"iss": ISSUER, "sub": "user-123", "azp": CLIENT_ID, "exp": now + 300}
    unsigned = jwt.encode(claims, key="", algorithm="none", headers={"kid": KID})

    assert_unauthorized(client.get("/protected", headers=_bearer(unsigned)))


def test_token_using_symmetric_algorithm_is_rejected(client):
    now = int(time.time())
    claims = {"iss": ISSUER, "sub": "user-123", "azp": CLIENT_ID, "exp": now + 300}
    forged = jwt.encode(claims, "x" * 32, algorithm="HS256", headers={"kid": KID})

    assert_unauthorized(client.get("/protected", headers=_bearer(forged)))


def test_unreachable_keycloak_rejects_instead_of_crashing(client, make_token, monkeypatch):
    def unreachable(self):
        raise PyJWKClientConnectionError("Keycloak is down")

    monkeypatch.setattr(PyJWKClient, "fetch_data", unreachable)

    assert_unauthorized(client.get("/protected", headers=_bearer(make_token())))


def test_rejection_is_logged_without_the_token(client, make_token, caplog):
    token = make_token(exp=1)

    with caplog.at_level(logging.WARNING):
        client.get("/protected", headers=_bearer(token))

    assert "Token rejected" in caplog.text
    assert token not in caplog.text


# --------------------------------------------------------------- /api/me


def test_me_requires_login(client):
    assert_unauthorized(client.get("/api/me"))


def test_me_returns_identity_from_the_token(client, make_token):
    response = client.get("/api/me", headers=_bearer(make_token()))

    assert response.status_code == 200
    assert response.get_json() == {
        "sub": "user-123",
        "username": "alice",
        "email": "alice@example.com",
    }


def test_me_handles_missing_optional_claims(client, make_token):
    token = make_token(preferred_username=None, email=None)

    response = client.get("/api/me", headers=_bearer(token))

    assert response.status_code == 200
    assert response.get_json() == {"sub": "user-123", "username": None, "email": None}


# ---------------------------------------------------------------- settings


def test_keycloak_settings_have_local_defaults(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    for name in ("KEYCLOAK_ISSUER", "KEYCLOAK_JWKS_URL", "KEYCLOAK_CLIENT_ID"):
        monkeypatch.delenv(name, raising=False)

    config = settings()

    assert config["KEYCLOAK_ISSUER"] == ISSUER
    assert config["KEYCLOAK_JWKS_URL"] == JWKS_URL
    assert config["KEYCLOAK_CLIENT_ID"] == CLIENT_ID


def test_keycloak_settings_can_be_overridden(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("KEYCLOAK_ISSUER", "https://id.example.org/realms/cmt")
    monkeypatch.setenv("KEYCLOAK_CLIENT_ID", "web")

    config = settings()

    assert config["KEYCLOAK_ISSUER"] == "https://id.example.org/realms/cmt"
    assert config["KEYCLOAK_CLIENT_ID"] == "web"
