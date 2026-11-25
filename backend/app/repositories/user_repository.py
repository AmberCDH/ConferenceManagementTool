"""Persistence for application users linked to Keycloak subjects."""

from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models.identity import KeycloakIdentity
from app.models.schema import User


class UserRepository:
    def ensure(self, identity: KeycloakIdentity) -> User:
        """Return the row for a Keycloak subject, creating it on first sight."""
        with Session(get_engine(), expire_on_commit=False) as session:
            user = session.get(User, identity.subject)
            if user is not None:
                return user
            now = datetime.now(UTC).replace(tzinfo=None)
            user = User(
                id=identity.subject,
                firstname=identity.firstname,
                lastname=identity.lastname,
                email=identity.email,
                created_at=now,
                updated_at=now,
            )
            session.add(user)
            try:
                session.commit()
            except IntegrityError:
                # A concurrent request may have created the same subject first.
                session.rollback()
                existing = session.get(User, identity.subject)
                if existing is None:
                    raise
                return existing
            return user
