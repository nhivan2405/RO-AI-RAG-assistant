"""Account registration and revocable local-session orchestration."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sqlite3
from typing import Any, Mapping
from uuid import uuid4

from src.auth.config import AuthSettings
from src.auth.exceptions import (
    InvalidCredentialsError,
    InvalidSessionError,
    RegistrationError,
)
from src.auth.models import SessionRecord, UserRecord
from src.auth.repository import SessionRepository, UserRepository
from src.auth.security import (
    create_session_token,
    hash_password,
    hash_token,
    validate_email,
    verify_password,
)
from src.config import load_config
from src.storage.database import StorageDatabase


class AuthenticationService:
    """Manage personal accounts without exposing password hashes or raw sessions."""

    def __init__(
        self,
        settings: AuthSettings,
        users: UserRepository,
        sessions: SessionRepository,
    ) -> None:
        self.settings = settings
        self.users = users
        self.sessions = sessions

    def register(self, email: str, password: str) -> UserRecord:
        """Create one normalized user account with a salted password hash."""
        normalized_email = validate_email(email)
        user = _new_user(normalized_email, password)
        try:
            self.users.create(user)
        except sqlite3.IntegrityError as error:
            raise RegistrationError("Email is already registered") from error
        return user

    def login(self, email: str, password: str) -> tuple[UserRecord, str, datetime]:
        """Authenticate credentials and create an opaque expiring session."""
        normalized_email = validate_email(email)
        user = self.users.get_by_email(normalized_email)
        if user is None or not verify_password(password, user.password_hash):
            raise InvalidCredentialsError("Email or password is incorrect")
        token = create_session_token()
        session = _new_session(user.id, token, self.settings.session_ttl_seconds)
        self.sessions.create(session)
        return user, token, session.expires_at

    def current_user(self, token: str) -> UserRecord:
        """Resolve the authenticated user for a valid bearer token."""
        session = self.sessions.get_active_by_token_hash(hash_token(token))
        if session is None:
            raise InvalidSessionError("Session is invalid, expired, or revoked")
        user = self.users.get(session.user_id)
        if user is None:
            raise InvalidSessionError("Session user no longer exists")
        return user

    def logout(self, token: str) -> None:
        """Revoke a bearer token so it cannot authenticate again."""
        if not self.sessions.revoke_by_token_hash(hash_token(token)):
            raise InvalidSessionError("Session is invalid, expired, or revoked")


def create_authentication_service(
    config: Mapping[str, Mapping[str, Any]] | None = None,
) -> AuthenticationService:
    """Build authentication services without initializing RAG infrastructure."""
    resolved_config = config if config is not None else load_config()
    settings = AuthSettings.from_config(resolved_config)
    storage_path = resolved_config["application"]["storage_path"]
    database = StorageDatabase(str(storage_path))
    return AuthenticationService(
        settings,
        UserRepository(database),
        SessionRepository(database),
    )


def _new_user(email: str, password: str) -> UserRecord:
    timestamp = datetime.now(timezone.utc)
    return UserRecord(
        id=str(uuid4()),
        email=email,
        password_hash=hash_password(password),
        created_at=timestamp,
        updated_at=timestamp,
    )


def _new_session(user_id: str, token: str, ttl_seconds: int) -> SessionRecord:
    created_at = datetime.now(timezone.utc)
    return SessionRecord(
        id=str(uuid4()),
        user_id=user_id,
        token_hash=hash_token(token),
        created_at=created_at,
        expires_at=created_at + timedelta(seconds=ttl_seconds),
        revoked_at=None,
    )
