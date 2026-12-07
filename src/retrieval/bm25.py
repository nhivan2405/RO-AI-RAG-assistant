"""Persistent owner-scoped BM25 for uploaded document chunks."""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from contextlib import contextmanager
import json
import math
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterator

from src.chunking.chunker import Chunk
from src.retrieval.document_retrieval import RetrievalRequest


TOKEN_PATTERN = re.compile(r"[^\W_]+(?:[._+/#%=^-][^\W_]+)*(?:\+\+|#|%)?", re.UNICODE)


def tokenize(text: str) -> list[str]:
    """Keep Unicode words and technical identifiers intact."""
    return TOKEN_PATTERN.findall(text.casefold())


class BM25Index:
    """Keep lexical snapshots in a separate versioned SQLite database."""

    def __init__(self, storage_path: str | Path) -> None:
        self.path = Path(storage_path) / "bm25_v1.db"

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            connection.executescript(
                "CREATE TABLE IF NOT EXISTS documents ("
                "user_id TEXT NOT NULL, document_id TEXT NOT NULL, "
                "sha256 TEXT NOT NULL, chunk_count INTEGER NOT NULL, "
                "PRIMARY KEY(user_id, document_id));"
                "CREATE TABLE IF NOT EXISTS chunks ("
                "user_id TEXT NOT NULL, document_id TEXT NOT NULL, "
                "chunk_id TEXT NOT NULL, payload TEXT NOT NULL, tokens TEXT NOT NULL, "
                "PRIMARY KEY(user_id, document_id, chunk_id), "
                "FOREIGN KEY(user_id, document_id) "
                "REFERENCES documents(user_id, document_id) ON DELETE CASCADE);"
            )
            with connection:
                yield connection
        finally:
            connection.close()

    def replace_document(
        self,
        user_id: str,
        document_id: str,
        sha256: str,
        chunks: Sequence[Chunk],
    ) -> None:
        if (
            not user_id
            or not document_id
            or not sha256
            or any(
                chunk.user_id != user_id or chunk.document_id != document_id
                for chunk in chunks
            )
        ):
            raise ValueError("Invalid lexical index scope")
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM documents WHERE user_id=? AND document_id=?",
                (user_id, document_id),
            )
            connection.execute(
                "INSERT INTO documents VALUES (?, ?, ?, ?)",
                (user_id, document_id, sha256, len(chunks)),
            )
            for chunk in chunks:
                payload = {
                    "text": chunk.text,
                    "source": chunk.source,
                    "page": chunk.page,
                    "section": chunk.section,
                    "chunk_id": chunk.chunk_id,
                    "split_reason": chunk.split_reason,
                    "user_id": user_id,
                    "document_id": document_id,
                    "filename": chunk.filename,
                    "chunk_index": chunk.chunk_index,
                }
                connection.execute(
                    "INSERT INTO chunks VALUES (?, ?, ?, ?, ?)",
                    (
                        user_id,
                        document_id,
                        chunk.chunk_id,
                        json.dumps(payload, ensure_ascii=False),
                        json.dumps(tokenize(chunk.text), ensure_ascii=False),
                    ),
                )

    def delete_document(self, user_id: str, document_id: str) -> None:
        if not user_id or not document_id:
            raise ValueError("Invalid lexical index scope")
        if not self.path.exists():
            return
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM documents WHERE user_id=? AND document_id=?",
                (user_id, document_id),
            )

    def complete(self, user_id: str, documents: Mapping[str, tuple[str, int]]) -> bool:
        if (
            not user_id
            or not documents
            or any(not document_id for document_id in documents)
            or not self.path.exists()
        ):
            return False
        with self._connect() as connection:
            for document_id, (sha256, count) in documents.items():
                row = connection.execute(
                    "SELECT d.sha256, d.chunk_count, COUNT(c.chunk_id) AS actual "
                    "FROM documents d "
                    "LEFT JOIN chunks c ON c.user_id=d.user_id "
                    "AND c.document_id=d.document_id "
                    "WHERE d.user_id=? AND d.document_id=? "
                    "GROUP BY d.user_id, d.document_id",
                    (user_id, document_id),
                ).fetchone()
                if (
                    row is None
                    or row["sha256"] != sha256
                    or row["chunk_count"] != count
                    or row["actual"] != count
                ):
                    return False
        return True

    def search(
        self,
        request: RetrievalRequest,
        k1: float = 1.2,
        b: float = 0.75,
    ) -> list[dict[str, Any]]:
        query = set(tokenize(request.query))
        if not query or request.top_k <= 0 or not self.path.exists():
            return []
        placeholders = ",".join("?" for _ in request.document_ids)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload, tokens FROM chunks "
                f"WHERE user_id=? AND document_id IN ({placeholders})",
                (request.user_id, *request.document_ids),
            ).fetchall()
        if not rows:
            return []
        entries = [
            (json.loads(row["payload"]), Counter(json.loads(row["tokens"])))
            for row in rows
        ]
        average = sum(sum(tokens.values()) for _, tokens in entries) / len(entries)
        frequency = Counter(
            term
            for _, tokens in entries
            for term in tokens
            if term in query
        )
        ranked = []
        for payload, tokens in entries:
            length = sum(tokens.values())
            score = 0.0
            for term in query:
                count = tokens[term]
                if count:
                    idf = math.log(
                        1
                        + (len(entries) - frequency[term] + 0.5)
                        / (frequency[term] + 0.5)
                    )
                    normalization = count + k1 * (
                        1 - b + b * length / average
                    )
                    score += idf * count * (k1 + 1) / normalization
            if score > 0:
                ranked.append({"score": score, **payload})
        ranked.sort(key=lambda hit: (-hit["score"], hit["chunk_id"]))
        return ranked[:request.top_k]


class BM25DocumentRetriever:
    """Expose scoped lexical search through the retrieval request contract."""

    def __init__(self, index: BM25Index, k1: float = 1.2, b: float = 0.75) -> None:
        self.index, self.k1, self.b = index, k1, b

    def search(self, request: RetrievalRequest) -> list[dict[str, Any]]:
        return self.index.search(request, self.k1, self.b)

    def list_chunks(
        self,
        user_id: str,
        document_ids: Sequence[str],
        limit: int,
    ) -> list[dict[str, Any]]:
        if not user_id or not document_ids or any(not item for item in document_ids):
            raise ValueError("Scoped retrieval requires a user and selected documents")
        if limit <= 0 or not self.index.path.exists():
            return []
        placeholders = ",".join("?" for _ in document_ids)
        with self.index._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM chunks "
                f"WHERE user_id=? AND document_id IN ({placeholders})",
                (user_id, *document_ids),
            ).fetchall()
        chunks = [json.loads(row["payload"]) for row in rows]
        chunks.sort(key=lambda item: (item["document_id"], item["chunk_index"]))
        return chunks[:limit]
