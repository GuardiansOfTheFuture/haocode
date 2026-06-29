"""SQLite repository implementation."""

import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from .base import AbstractRepository, ConversationRecord, MessageRecord


class SQLiteRepository(AbstractRepository):
    """SQLite data repository implementation."""

    def __init__(self, db_path: str = "data/agent.db"):
        self._db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row

    def init_db(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                model_config TEXT
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                tool_calls TEXT,
                tool_results TEXT,
                model TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
            );
            CREATE INDEX IF NOT EXISTS idx_messages_conv
                ON messages(conversation_id);
        """)
        self._conn.commit()

    def create_conversation(
        self, title: str, model_config: str | None = None
    ) -> ConversationRecord:
        now = datetime.now().isoformat()
        conv = ConversationRecord(
            id=str(uuid.uuid4()),
            title=title,
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
            model_config_json=model_config,
        )
        self._conn.execute(
            "INSERT INTO conversations (id, title, created_at, updated_at, model_config) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                conv.id,
                conv.title,
                conv.created_at.isoformat(),
                conv.updated_at.isoformat(),
                conv.model_config_json,
            ),
        )
        self._conn.commit()
        return conv

    def get_conversation(self, conversation_id: str) -> ConversationRecord | None:
        row = self._conn.execute(
            "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
        ).fetchone()
        if not row:
            return None
        return ConversationRecord(
            id=row["id"],
            title=row["title"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            model_config_json=row["model_config"],
        )

    def list_conversations(self, limit: int = 50) -> list[ConversationRecord]:
        rows = self._conn.execute(
            "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            ConversationRecord(
                id=r["id"],
                title=r["title"],
                created_at=datetime.fromisoformat(r["created_at"]),
                updated_at=datetime.fromisoformat(r["updated_at"]),
                model_config_json=r["model_config"],
            )
            for r in rows
        ]

    def update_conversation(
        self, conversation_id: str, title: str | None = None
    ) -> None:
        now = datetime.now().isoformat()
        if title:
            self._conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title, now, conversation_id),
            )
        else:
            self._conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
        self._conn.commit()

    def delete_conversation(self, conversation_id: str) -> None:
        self._conn.execute(
            "DELETE FROM messages WHERE conversation_id = ?", (conversation_id,)
        )
        self._conn.execute(
            "DELETE FROM conversations WHERE id = ?", (conversation_id,)
        )
        self._conn.commit()

    def add_message(self, message: MessageRecord) -> MessageRecord:
        now = datetime.now().isoformat()
        cursor = self._conn.execute(
            "INSERT INTO messages "
            "(conversation_id, role, content, tool_calls, tool_results, model, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                message.conversation_id,
                message.role,
                message.content,
                message.tool_calls_json,
                message.tool_results_json,
                message.model,
                now,
            ),
        )
        self._conn.commit()
        message.id = cursor.lastrowid
        message.created_at = datetime.fromisoformat(now)
        return message

    def get_messages(
        self, conversation_id: str, limit: int | None = None
    ) -> list[MessageRecord]:
        sql = "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC"
        if limit:
            sql += f" LIMIT {limit}"
        rows = self._conn.execute(sql, (conversation_id,)).fetchall()
        return [
            MessageRecord(
                id=r["id"],
                conversation_id=r["conversation_id"],
                role=r["role"],
                content=r["content"],
                tool_calls_json=r["tool_calls"],
                tool_results_json=r["tool_results"],
                model=r["model"],
                created_at=datetime.fromisoformat(r["created_at"]),
            )
            for r in rows
        ]

    def delete_messages(self, conversation_id: str) -> None:
        self._conn.execute(
            "DELETE FROM messages WHERE conversation_id = ?", (conversation_id,)
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
