"""The authenticated identity carried by Keycloak access-token claims."""

from collections.abc import Mapping
from dataclasses import dataclass

MAX_CLAIM_LENGTH = 255


@dataclass(frozen=True, slots=True)
class KeycloakIdentity:
    """The subject and profile fields stored in the application's Users table."""

    subject: str
    firstname: str
    lastname: str
    email: str

    @classmethod
    def from_claims(cls, claims: Mapping[str, object]) -> "KeycloakIdentity":
        subject = _claim(claims.get("sub"))
        username = _claim(claims.get("preferred_username"))
        return cls(
            subject=subject,
            firstname=_claim(claims.get("given_name")) or username or subject,
            lastname=_claim(claims.get("family_name")),
            email=_claim(claims.get("email")),
        )


def _claim(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:MAX_CLAIM_LENGTH]
