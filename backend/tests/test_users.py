"""Linking a Keycloak subject to the application's Users table."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import KeycloakIdentity
from app.models.schema import User
from app.repositories.user_repository import UserRepository


def test_identity_maps_keycloak_profile_claims():
    identity = KeycloakIdentity.from_claims({
        "sub": "kc-123",
        "given_name": "Amber",
        "family_name": "Smith",
        "email": "amber@example.test",
    })

    assert identity == KeycloakIdentity("kc-123", "Amber", "Smith", "amber@example.test")


def test_identity_falls_back_to_username_then_subject():
    assert KeycloakIdentity.from_claims({
        "sub": "kc-1", "preferred_username": "amber",
    }) == KeycloakIdentity("kc-1", "amber", "", "")
    assert KeycloakIdentity.from_claims({"sub": "kc-1"}) == (
        KeycloakIdentity("kc-1", "kc-1", "", "")
    )


def test_user_repository_creates_the_subject_once(app):
    first = KeycloakIdentity("subject-1", "Amber", "Smith", "amber@example.test")
    with app.app_context():
        UserRepository().ensure(first)
        UserRepository().ensure(
            KeycloakIdentity("subject-1", "Changed", "Name", "other@example.test"),
        )

    with Session(app.extensions["db_engine"]) as session:
        users = list(session.scalars(select(User).where(User.id == "subject-1")))
    assert len(users) == 1
    assert (users[0].firstname, users[0].lastname, users[0].email) == (
        "Amber", "Smith", "amber@example.test",
    )
