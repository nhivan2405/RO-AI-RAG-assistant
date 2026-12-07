"""Repositories for users and revocable bearer sessions."""
from __future__ import annotations

from datetime import datetime, timezone
import sqlite3
from typing import Iterable

from src.auth.models import SessionRecord, UserRecord
from src.storage.database import StorageDatabase


class UserRepository:
    """Persist and find local user accounts."""

    def __init__(self, database: StorageDatabase) -> None:
        self.database = database

    def create(self, user: UserRecord) -> None:
        """Insert a user with a unique normalized email."""
        self.database.initialize()
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO users (id, email, password_hash, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                _user_values(user),
            )

    def get_by_email(self, email: str) -> UserRecord | None:
        """Return a user by normalized email when present."""
        self.database.initialize()
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE email = ?", (email,)
            ).fetchone()
        return _to_user(row) if row is not None else None

    def get(self, user_id: str) -> UserRecord | None:
        """Return one user by ID when present."""
        self.database.initialize()
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return _to_user(row) if row is not None else None


class SessionRepository:
    """Persist, resolve, and revoke hashed bearer sessions."""

    def __init__(self, database: StorageDatabase) -> None:
        self.database = database

    def create(self, session: SessionRecord) -> None:
        """Insert one session token hash."""
        self.database.initialize()
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO sessions (
                    id, user_id, token_hash, created_at, expires_at, revoked_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                _session_values(session),
            )

    def get_active_by_token_hash(self, token_hash: str) -> SessionRecord | None:
        """Return a non-revoked and non-expired session by token hash."""
        self.database.initialize()
        now = _timestamp(datetime.now(timezone.utc))
        with self.database.transaction() as connection:
            row = connection.execute(
                """
                SELECT * FROM sessions
                WHERE token_hash = ? AND revoked_at IS NULL AND expires_at > ?
                """,
                (token_hash, now),
            ).fetchone()
        return _to_session(row) if row is not None else None

    def revoke_by_token_hash(self, token_hash: str) -> bool:
        """Revoke one active session without deleting audit metadata."""
        self.database.initialize()
        timestamp = _timestamp(datetime.now(timezone.utc))
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE sessions SET revoked_at = ?
                WHERE token_hash = ? AND revoked_at IS NULL
                """,
                (timestamp, token_hash),
            )
        return cursor.rowcount == 1


def _user_values(user: UserRecord) -> Iterable[str]:
    return (
        user.id,
        user.email,
        user.password_hash,
        _timestamp(user.created_at),
        _timestamp(user.updated_at),
    )


def _session_values(session: SessionRecord) -> Iterable[str | None]:
    return (
        session.id,
        session.user_id,
        session.token_hash,
        _timestamp(session.created_at),
        _timestamp(session.expires_at),
        _timestamp(session.revoked_at) if session.revoked_at else None,
    )


def _to_user(row: sqlite3.Row) -> UserRecord:
    return UserRecord(
        id=str(row["id"]),
        email=str(row["email"]),
        password_hash=str(row["password_hash"]),
        created_at=_from_timestamp(str(row["created_at"])),
        updated_at=_from_timestamp(str(row["updated_at"])),
    )


def _to_session(row: sqlite3.Row) -> SessionRecord:
    return SessionRecord(
        id=str(row["id"]),
        user_id=str(row["user_id"]),
        token_hash=str(row["token_hash"]),
        created_at=_from_timestamp(str(row["created_at"])),
        expires_at=_from_timestamp(str(row["expires_at"])),
        revoked_at=(
            _from_timestamp(str(row["revoked_at"]))
            if row["revoked_at"]
            else None
        ),
    )


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _from_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value)
