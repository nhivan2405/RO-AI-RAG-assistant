"""SQLite persistence for user-owned conversations and messages."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Iterable

from src.chat.models import ConversationRecord, MessageRecord
from src.storage.database import StorageDatabase


class ConversationRepository:
    def __init__(self, database: StorageDatabase) -> None:
        self.database = database

    def create(self, conversation: ConversationRecord) -> None:
        self.database.initialize()
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO conversations "
                "(id, user_id, title, created_at, updated_at, deleted_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                _conversation_values(conversation),
            )

    def get(self, conversation_id: str, user_id: str) -> ConversationRecord | None:
        self.database.initialize()
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM conversations "
                "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
                (conversation_id, user_id),
            ).fetchone()
        return _to_conversation(row) if row else None

    def list_for_user(self, user_id: str) -> list[ConversationRecord]:
        self.database.initialize()
        with self.database.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM conversations "
                "WHERE user_id = ? AND deleted_at IS NULL "
                "ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
        return [_to_conversation(row) for row in rows]

    def delete(self, conversation_id: str, user_id: str) -> bool:
        timestamp = _timestamp(datetime.now(timezone.utc))
        self.database.initialize()
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE conversations SET deleted_at = ?, updated_at = ? "
                "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
                (timestamp, timestamp, conversation_id, user_id),
            )
        return cursor.rowcount == 1

    def rename(
        self,
        conversation_id: str,
        user_id: str,
        title: str,
    ) -> ConversationRecord | None:
        timestamp = _timestamp(datetime.now(timezone.utc))
        self.database.initialize()
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE conversations SET title = ?, updated_at = ? "
                "WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
                (title, timestamp, conversation_id, user_id),
            )
        return self.get(conversation_id, user_id) if cursor.rowcount == 1 else None

    def add_message(self, message: MessageRecord) -> None:
        self.database.initialize()
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO messages "
                "(id, conversation_id, role, content, citations_json, "
                "created_at, retrieved_chunk_count) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                _message_values(message),
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (_timestamp(message.created_at), message.conversation_id),
            )

    def list_messages(self, conversation_id: str, user_id: str) -> list[MessageRecord]:
        if self.get(conversation_id, user_id) is None:
            return []
        with self.database.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM messages "
                "WHERE conversation_id = ? ORDER BY created_at ASC",
                (conversation_id,),
            ).fetchall()
        return [_to_message(row) for row in rows]


def _conversation_values(conversation: ConversationRecord) -> Iterable[str | None]:
    return (
        conversation.id,
        conversation.user_id,
        conversation.title,
        _timestamp(conversation.created_at),
        _timestamp(conversation.updated_at),
        _timestamp(conversation.deleted_at) if conversation.deleted_at else None,
    )


def _message_values(message: MessageRecord) -> Iterable[str | int]:
    return (
        message.id,
        message.conversation_id,
        message.role,
        message.content,
        json.dumps(message.citations, ensure_ascii=False),
        _timestamp(message.created_at),
        message.retrieved_chunk_count,
    )


def _to_conversation(row) -> ConversationRecord:
    return ConversationRecord(
        str(row["id"]),
        str(row["user_id"]),
        str(row["title"]),
        _from_timestamp(str(row["created_at"])),
        _from_timestamp(str(row["updated_at"])),
        _from_timestamp(str(row["deleted_at"])) if row["deleted_at"] else None,
    )


def _to_message(row) -> MessageRecord:
    return MessageRecord(
        str(row["id"]),
        str(row["conversation_id"]),
        str(row["role"]),
        str(row["content"]),
        json.loads(str(row["citations_json"])),
        _from_timestamp(str(row["created_at"])),
        int(row["retrieved_chunk_count"]),
    )


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _from_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value)
