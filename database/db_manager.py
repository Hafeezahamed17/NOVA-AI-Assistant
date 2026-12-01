"""SQLite operations for conversations and chat messages."""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


def _database_path(db_path: str | Path | None = None) -> Path:
    configured = db_path or os.getenv("NOVA_DATABASE_PATH", "nova.sqlite3")
    path = Path(configured)
    if not path.is_absolute():
        path = Path(__file__).resolve().parent.parent / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    connection = sqlite3.connect(_database_path(db_path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def _connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Commit successful operations and always close the SQLite connection."""
    connection = _connect(db_path)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db(db_path: str | Path | None = None) -> None:
    """Create the conversation and message tables if they do not exist."""
    with _connection(db_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'New chat',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                sources_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
                    ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_messages_conversation
                ON messages(conversation_id, id);
            """
        )


def create_conversation(db_path: str | Path | None = None) -> str:
    """Create and return a new conversation ID."""
    conversation_id = uuid.uuid4().hex
    now = _now()
    with _connection(db_path) as connection:
        connection.execute(
            "INSERT INTO conversations (id, title, created_at, updated_at) "
            "VALUES (?, 'New chat', ?, ?)",
            (conversation_id, now, now),
        )
    return conversation_id


def list_conversations(db_path: str | Path | None = None) -> list[dict[str, str]]:
    """Return conversations with the most recently active first."""
    with _connection(db_path) as connection:
        rows = connection.execute(
            "SELECT id, title, created_at, updated_at FROM conversations "
            "ORDER BY updated_at DESC, created_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def get_conversation(
    conversation_id: str, db_path: str | Path | None = None
) -> dict[str, str] | None:
    """Return one conversation or None if it does not exist."""
    with _connection(db_path) as connection:
        row = connection.execute(
            "SELECT id, title, created_at, updated_at FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
    return dict(row) if row else None


def rename_conversation(
    conversation_id: str, title: str, db_path: str | Path | None = None
) -> bool:
    """Rename a conversation without changing its messages."""
    clean_title = " ".join(title.split()) if isinstance(title, str) else ""
    if not clean_title:
        raise ValueError("Conversation title cannot be empty.")
    if len(clean_title) > 80:
        clean_title = clean_title[:80].rstrip()
    with _connection(db_path) as connection:
        cursor = connection.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
            (clean_title, _now(), conversation_id),
        )
    return cursor.rowcount == 1


def delete_conversation(
    conversation_id: str, db_path: str | Path | None = None
) -> bool:
    """Delete a conversation and its messages after an explicit UI confirmation."""
    with _connection(db_path) as connection:
        cursor = connection.execute(
            "DELETE FROM conversations WHERE id = ?", (conversation_id,)
        )
    return cursor.rowcount == 1


def replace_latest_assistant_message(
    conversation_id: str,
    content: str,
    sources: list[dict[str, str]] | None = None,
    db_path: str | Path | None = None,
) -> bool:
    """Replace only the most recent assistant reply, for safe regeneration."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Assistant content cannot be empty.")
    with _connection(db_path) as connection:
        cursor = connection.execute(
            "UPDATE messages SET content = ?, sources_json = ?, created_at = ? "
            "WHERE id = (SELECT id FROM messages WHERE conversation_id = ? "
            "AND role = 'assistant' ORDER BY id DESC LIMIT 1)",
            (content, json.dumps(sources or []), _now(), conversation_id),
        )
        if cursor.rowcount:
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (_now(), conversation_id),
            )
    return cursor.rowcount == 1


def add_message(
    conversation_id: str,
    role: str,
    content: str,
    sources: list[dict[str, str]] | None = None,
    db_path: str | Path | None = None,
) -> None:
    """Store a user or assistant message and update conversation activity."""
    if role not in {"user", "assistant"}:
        raise ValueError("Message role must be 'user' or 'assistant'.")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Message content cannot be empty.")

    now = _now()
    with _connection(db_path) as connection:
        connection.execute(
            "INSERT INTO messages "
            "(conversation_id, role, content, sources_json, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (conversation_id, role, content, json.dumps(sources or []), now),
        )
        connection.execute(
            "UPDATE conversations SET updated_at = ?, "
            "title = CASE WHEN title = 'New chat' AND ? = 'user' "
            "THEN ? ELSE title END WHERE id = ?",
            (now, role, content.strip().replace("\n", " ")[:60], conversation_id),
        )


def get_messages(
    conversation_id: str, db_path: str | Path | None = None
) -> list[dict]:
    """Load a conversation's messages in order, including saved source links."""
    with _connection(db_path) as connection:
        rows = connection.execute(
            "SELECT role, content, sources_json, created_at FROM messages "
            "WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        ).fetchall()

    messages = []
    for row in rows:
        messages.append(
            {
                "role": row["role"],
                "content": row["content"],
                "sources": json.loads(row["sources_json"]),
                "created_at": row["created_at"],
            }
        )
    return messages


def clear_conversation(
    conversation_id: str, db_path: str | Path | None = None
) -> None:
    """Remove all messages from a conversation and reset its title."""
    with _connection(db_path) as connection:
        connection.execute(
            "DELETE FROM messages WHERE conversation_id = ?", (conversation_id,)
        )
        connection.execute(
            "UPDATE conversations SET title = 'New chat', updated_at = ? WHERE id = ?",
            (_now(), conversation_id),
        )
