"""Transactional SQLite storage for independent AILA conversations.

This module is intentionally separate from ``History`` and the agent runtime.
It stores complete message payloads and does not apply LLM context limits.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "conversations.db"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _message_time(message: dict[str, Any], fallback: str) -> str:
    value = message.get("timestamp") or message.get("created_at") or message.get("time")
    return str(value) if value is not None else fallback


class ConversationError(Exception):
    """Base class for conversation storage errors."""


class ConversationNotFound(ConversationError):
    """Raised when an operation references a conversation that does not exist."""


class ConversationStore:
    """SQLite repository for conversations and their complete message payloads."""

    def __init__(self, db_path: str | os.PathLike[str] = DEFAULT_DB_PATH, *, busy_timeout_ms: int = 10000):
        self.db_path = Path(db_path).expanduser().resolve()
        self.busy_timeout_ms = max(0, int(busy_timeout_ms))
        self._schema_lock = threading.Lock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(
            str(self.db_path), timeout=self.busy_timeout_ms / 1000,
            isolation_level=None,
        )
        try:
            conn.row_factory = sqlite3.Row
            conn.execute(f"PRAGMA busy_timeout = {self.busy_timeout_ms}")
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA synchronous = FULL")
            yield conn
        finally:
            conn.close()

    def _initialize(self) -> None:
        with self._schema_lock, self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = FULL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active'
                        CHECK (status IN ('active', 'archived')),
                    message_count INTEGER NOT NULL DEFAULT 0 CHECK (message_count >= 0),
                    modality TEXT NOT NULL DEFAULT 'legacy'
                        CHECK (modality IN ('text', 'voice', 'legacy'))
                );
                CREATE INDEX IF NOT EXISTS idx_conversations_recent
                    ON conversations(status, updated_at DESC);
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    sequence INTEGER NOT NULL CHECK (sequence >= 0),
                    timestamp TEXT NOT NULL,
                    role TEXT NOT NULL,
                    payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
                    UNIQUE(conversation_id, sequence)
                );
                CREATE INDEX IF NOT EXISTS idx_messages_conversation_sequence
                    ON messages(conversation_id, sequence);
                CREATE TABLE IF NOT EXISTS migrations (
                    source_path TEXT PRIMARY KEY,
                    source_sha256 TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    imported_count INTEGER NOT NULL,
                    backup_path TEXT NOT NULL,
                    migrated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS voice_conversation_state (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    conversation_id TEXT NOT NULL REFERENCES conversations(id)
                );
                """
            )
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(conversations)")}
            if "modality" not in columns:
                # Rows from earlier releases have no reliable source marker.
                conn.execute("ALTER TABLE conversations ADD COLUMN modality TEXT NOT NULL DEFAULT 'legacy'")

    @staticmethod
    def _conversation(row: sqlite3.Row) -> dict[str, Any]:
        return dict(row)

    def create_conversation(self, title: str = "Nova conversa", *, modality: str = "text") -> dict[str, Any]:
        if modality not in {"text", "voice", "legacy"}:
            raise ValueError("Modalidade de conversa inválida.")
        now, conversation_id = _now(), uuid.uuid4().hex
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO conversations(id,title,created_at,updated_at,status,message_count,modality) "
                "VALUES(?,?,?,?,'active',0,?)",
                (conversation_id, str(title), now, now, modality),
            )
            row = conn.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
            conn.commit()
        return self._conversation(row)

    def list_conversations(self, *, include_archived: bool = False, modality: str = "text") -> list[dict[str, Any]]:
        with self._connect() as conn:
            if include_archived:
                rows = conn.execute(
                    "SELECT * FROM conversations WHERE modality=? ORDER BY updated_at DESC, id", (modality,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM conversations WHERE status='active' AND modality=? ORDER BY updated_at DESC, id", (modality,)
                ).fetchall()
        return [self._conversation(row) for row in rows]

    def get_or_create_voice_conversation(self) -> dict[str, Any]:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT c.* FROM voice_conversation_state s JOIN conversations c ON c.id=s.conversation_id WHERE s.singleton=1"
            ).fetchone()
            if row is None or row["status"] != "active" or row["modality"] != "voice":
                now, conversation_id = _now(), uuid.uuid4().hex
                conn.execute(
                    "INSERT INTO conversations(id,title,created_at,updated_at,status,message_count,modality) VALUES(?,?,?,?,'active',0,'voice')",
                    (conversation_id, "Conversa por voz", now, now),
                )
                conn.execute(
                    "INSERT INTO voice_conversation_state(singleton,conversation_id) VALUES(1,?) "
                    "ON CONFLICT(singleton) DO UPDATE SET conversation_id=excluded.conversation_id",
                    (conversation_id,),
                )
                row = conn.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
            conn.commit()
        return self._conversation(row)

    def reset_voice_conversation(self) -> dict[str, Any]:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            prior = conn.execute(
                "SELECT c.id FROM voice_conversation_state s JOIN conversations c ON c.id=s.conversation_id WHERE s.singleton=1"
            ).fetchone()
            if prior:
                conn.execute("UPDATE conversations SET status='archived' WHERE id=?", (prior["id"],))
            now, conversation_id = _now(), uuid.uuid4().hex
            conn.execute(
                "INSERT INTO conversations(id,title,created_at,updated_at,status,message_count,modality) VALUES(?,?,?,?,'active',0,'voice')",
                (conversation_id, "Conversa por voz", now, now),
            )
            conn.execute(
                "INSERT INTO voice_conversation_state(singleton,conversation_id) VALUES(1,?) "
                "ON CONFLICT(singleton) DO UPDATE SET conversation_id=excluded.conversation_id",
                (conversation_id,),
            )
            row = conn.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
            conn.commit()
        return self._conversation(row)

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
        return self._conversation(row) if row else None

    def get_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            exists = conn.execute("SELECT 1 FROM conversations WHERE id=?", (conversation_id,)).fetchone()
            if not exists:
                raise ConversationNotFound(conversation_id)
            rows = conn.execute(
                "SELECT payload_json FROM messages WHERE conversation_id=? ORDER BY sequence",
                (conversation_id,),
            ).fetchall()
        return [json.loads(row["payload_json"]) for row in rows]

    def get_messages_page(
        self, conversation_id: str, *, limit: int = 100, offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        """Return one ordered page and the full message count for a conversation."""
        limit = max(1, min(int(limit), 1000))
        offset = max(0, int(offset))
        with self._connect() as conn:
            conversation = conn.execute(
                "SELECT message_count FROM conversations WHERE id=?", (conversation_id,)
            ).fetchone()
            if conversation is None:
                raise ConversationNotFound(conversation_id)
            rows = conn.execute(
                "SELECT payload_json FROM messages WHERE conversation_id=? "
                "ORDER BY sequence LIMIT ? OFFSET ?",
                (conversation_id, limit, offset),
            ).fetchall()
        return [json.loads(row["payload_json"]) for row in rows], int(conversation["message_count"])

    def get_conversation_with_messages(self, conversation_id: str) -> dict[str, Any]:
        conversation = self.get_conversation(conversation_id)
        if conversation is None:
            raise ConversationNotFound(conversation_id)
        conversation["messages"] = self.get_messages(conversation_id)
        return conversation

    def save_messages(
        self, conversation_id: str, messages: Iterable[dict[str, Any]], *,
        replace: bool = False,
    ) -> int:
        """Append messages atomically, or replace the message list atomically."""
        prepared = []
        fallback = _now()
        for message in messages:
            if not isinstance(message, dict):
                raise ValueError("Cada mensagem precisa ser um objeto JSON.")
            if "role" not in message:
                raise ValueError("Cada mensagem precisa conter o campo role.")
            # Serialize the full object. No context compaction or content truncation here.
            payload = json.dumps(message, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            prepared.append((str(message["role"]), payload, _message_time(message, fallback)))

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conversation = conn.execute(
                "SELECT message_count FROM conversations WHERE id=?", (conversation_id,)
            ).fetchone()
            if conversation is None:
                conn.rollback()
                raise ConversationNotFound(conversation_id)
            if replace:
                conn.execute("DELETE FROM messages WHERE conversation_id=?", (conversation_id,))
                sequence = 0
            else:
                sequence = conn.execute(
                    "SELECT COALESCE(MAX(sequence)+1,0) FROM messages WHERE conversation_id=?",
                    (conversation_id,),
                ).fetchone()[0]
            for role, payload, timestamp in prepared:
                conn.execute(
                    "INSERT INTO messages(id,conversation_id,sequence,timestamp,role,payload_json) "
                    "VALUES(?,?,?,?,?,?)",
                    (uuid.uuid4().hex, conversation_id, sequence, timestamp, role, payload),
                )
                sequence += 1
            count = sequence if replace else int(conversation["message_count"]) + len(prepared)
            activity = _now()
            conn.execute(
                "UPDATE conversations SET message_count=?, updated_at=? WHERE id=?",
                (count, activity, conversation_id),
            )
            conn.commit()
        return len(prepared)

    def rename_conversation(self, conversation_id: str, title: str) -> dict[str, Any]:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute(
                "UPDATE conversations SET title=? WHERE id=?", (str(title), conversation_id)
            )
            if cursor.rowcount == 0:
                conn.rollback()
                raise ConversationNotFound(conversation_id)
            row = conn.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
            conn.commit()
        return self._conversation(row)

    def archive_conversation(self, conversation_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute(
                "UPDATE conversations SET status='archived' WHERE id=?", (conversation_id,)
            )
            if cursor.rowcount == 0:
                conn.rollback()
                raise ConversationNotFound(conversation_id)
            row = conn.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
            conn.commit()
        return self._conversation(row)

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute("DELETE FROM conversations WHERE id=?", (conversation_id,))
            conn.commit()
        return cursor.rowcount > 0

    def migrate_legacy_history(
        self, history_path: str | os.PathLike[str], *, title: str = "Conversa anterior",
    ) -> dict[str, Any] | None:
        """Back up and import legacy history once; the source file is never modified."""
        source = Path(history_path).expanduser().resolve()
        if not source.is_file():
            return None
        source_key = os.path.normcase(str(source))
        with self._connect() as conn:
            prior = conn.execute(
                "SELECT source_sha256,conversation_id,imported_count,backup_path,migrated_at "
                "FROM migrations WHERE source_path=?", (source_key,),
            ).fetchone()
        if prior:
            return {"already_migrated": True, **dict(prior)}

        raw = source.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, list) or any(not isinstance(item, dict) for item in parsed):
            raise ValueError("O histórico legado precisa ser uma lista JSON de mensagens-objeto.")

        backup = source.with_name(f"{source.name}.{datetime.now().strftime('%Y%m%dT%H%M%S%f')}.bak")
        shutil.copy2(source, backup)
        if hashlib.sha256(backup.read_bytes()).hexdigest() != digest:
            raise ConversationError("A validação do backup do histórico legado falhou.")

        now, conversation_id = _now(), uuid.uuid4().hex
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            prior = conn.execute(
                "SELECT source_sha256,conversation_id,imported_count,backup_path,migrated_at "
                "FROM migrations WHERE source_path=?", (source_key,),
            ).fetchone()
            if prior:
                conn.rollback()
                return {"already_migrated": True, **dict(prior)}
            conn.execute(
                "INSERT INTO conversations(id,title,created_at,updated_at,status,message_count,modality) "
                "VALUES(?,?,?,?,'active',?,'legacy')",
                (conversation_id, title, now, now, len(parsed)),
            )
            for sequence, message in enumerate(parsed):
                payload = json.dumps(message, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                conn.execute(
                    "INSERT INTO messages(id,conversation_id,sequence,timestamp,role,payload_json) "
                    "VALUES(?,?,?,?,?,?)",
                    (uuid.uuid4().hex, conversation_id, sequence, _message_time(message, now),
                     str(message.get("role", "unknown")), payload),
                )
            conn.execute(
                "INSERT INTO migrations(source_path,source_sha256,conversation_id,imported_count,backup_path,migrated_at) "
                "VALUES(?,?,?,?,?,?)",
                (source_key, digest, conversation_id, len(parsed), str(backup), now),
            )
            check_count = conn.execute(
                "SELECT COUNT(*) FROM messages WHERE conversation_id=?", (conversation_id,)
            ).fetchone()[0]
            check_rows = conn.execute(
                "SELECT sequence,payload_json FROM messages WHERE conversation_id=? ORDER BY sequence",
                (conversation_id,),
            ).fetchall()
            if check_count != len(parsed) or [row["sequence"] for row in check_rows] != list(range(len(parsed))):
                conn.rollback()
                raise ConversationError("A validação da migração falhou: contagem ou ordem divergente.")
            if [json.loads(row["payload_json"]) for row in check_rows] != parsed:
                conn.rollback()
                raise ConversationError("A validação da migração falhou: payload divergente.")
            conn.commit()

        with self._connect() as conn:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise ConversationError(f"Integridade SQLite após migração: {integrity}")
        return {
            "already_migrated": False, "conversation_id": conversation_id,
            "imported_count": len(parsed), "backup_path": str(backup),
            "source_sha256": digest, "migrated_at": now,
        }

