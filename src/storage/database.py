"""SQLite schema initialization and transaction management."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator


SCHEMA_VERSION = 5


class StorageDatabase:
    """Own the SQLite database used by application document metadata."""

    def __init__(self, storage_path: str | Path) -> None:
        self.storage_path = Path(storage_path)
        self.database_path = self.storage_path / "app.db"

    def initialize(self) -> None:
        """Create or migrate the schema without changing existing records."""
        self.storage_path.mkdir(parents=True, exist_ok=True)
        with self.transaction() as connection:
            self._initialize_schema_version(connection)
            self._apply_migrations(connection)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Provide one atomic database transaction with foreign keys enabled."""
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def schema_version(self) -> int:
        """Return the current schema version after initialization."""
        self.initialize()
        with self.transaction() as connection:
            row = connection.execute("SELECT version FROM schema_version").fetchone()
        return int(row["version"])

    def foreign_keys_enabled(self) -> bool:
        """Report whether new SQLite connections enforce foreign keys."""
        connection = self._connect()
        try:
            row = connection.execute("PRAGMA foreign_keys").fetchone()
            return bool(row[0])
        finally:
            connection.close()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @staticmethod
    def _initialize_schema_version(connection: sqlite3.Connection) -> None:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)"
        )
        row = connection.execute("SELECT version FROM schema_version").fetchone()
        if row is None:
            connection.execute("INSERT INTO schema_version (version) VALUES (0)")

    def _apply_migrations(self, connection: sqlite3.Connection) -> None:
        current_version = self._current_version(connection)
        while current_version < SCHEMA_VERSION:
            next_version = current_version + 1
            self._apply_migration(connection, next_version)
            connection.execute("UPDATE schema_version SET version = ?", (next_version,))
            current_version = next_version

    def _apply_migration(self, connection: sqlite3.Connection, version: int) -> None:
        if version == 1:
            self._create_documents_table(connection)
            return
        if version == 2:
            self._create_authentication_tables(connection)
            self._add_document_owner(connection)
            return
        if version == 3:
            self._add_document_index_metadata(connection)
            return
        if version == 4:
            self._create_conversation_tables(connection)
            return
        if version == 5:
            self._add_retrieval_count(connection)
            return
        raise ValueError(f"Unsupported database schema version: {version}")

    @staticmethod
    def _current_version(connection: sqlite3.Connection) -> int:
        row = connection.execute("SELECT version FROM schema_version").fetchone()
        return int(row["version"])

    @staticmethod
    def _create_documents_table(connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL UNIQUE,
                relative_path TEXT NOT NULL UNIQUE,
                sha256 TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL CHECK(size_bytes >= 0),
                status TEXT NOT NULL CHECK(status IN (
                    'stored', 'indexing', 'indexed', 'failed', 'deleted'
                )),
                error_code TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                deleted_at TEXT
            )
            """
        )

    @staticmethod
    def _create_authentication_tables(connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                revoked_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_sessions_token_hash "
            "ON sessions (token_hash)"
        )

    @staticmethod
    def _add_document_owner(connection: sqlite3.Connection) -> None:
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(documents)").fetchall()
        }
        if "user_id" not in columns:
            connection.execute(
                "ALTER TABLE documents ADD COLUMN user_id TEXT REFERENCES users(id)"
            )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_documents_user_status "
            "ON documents (user_id, status)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_documents_sha256_status "
            "ON documents (sha256, status)"
        )

    @staticmethod
    def _add_document_index_metadata(connection: sqlite3.Connection) -> None:
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(documents)").fetchall()
        }
        if "index_chunk_count" not in columns:
            connection.execute(
                "ALTER TABLE documents ADD COLUMN index_chunk_count "
                "INTEGER NOT NULL DEFAULT 0"
            )
        if "indexed_at" not in columns:
            connection.execute("ALTER TABLE documents ADD COLUMN indexed_at TEXT")

    @staticmethod
    def _create_conversation_tables(connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                deleted_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                citations_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_conversations_user_updated "
            "ON conversations (user_id, updated_at)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_conversation_created "
            "ON messages (conversation_id, created_at)"
        )

    @staticmethod
    def _add_retrieval_count(connection: sqlite3.Connection) -> None:
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(messages)").fetchall()
        }
        if "retrieved_chunk_count" not in columns:
            connection.execute(
                "ALTER TABLE messages ADD COLUMN retrieved_chunk_count "
                "INTEGER NOT NULL DEFAULT 0"
            )
