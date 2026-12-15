import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from backend.app.core.schemas import MessageRead, SessionRead


class MemoryStore:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connection() as connection:
            connection.executescript(
                """
                PRAGMA foreign_keys = ON;
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS messages_session_id_id
                    ON messages(session_id, id);
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def create_session(self, title: str = "New chat") -> SessionRead:
        session_id = str(uuid4())
        now = _now()
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (session_id, title, now, now),
            )
        return SessionRead(id=session_id, title=title, created_at=now, updated_at=now)

    def get_sessions(self) -> list[SessionRead]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT id, title, created_at, updated_at FROM sessions "
                "ORDER BY created_at, id"
            ).fetchall()
        return [SessionRead(**dict(row)) for row in rows]

    def session_exists(self, session_id: str) -> bool:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT 1 FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        return row is not None

    def add_message(self, session_id: str, role: str, content: str) -> MessageRead:
        now = _now()
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO messages (session_id, role, content, created_at) "
                "VALUES (?, ?, ?, ?)",
                (session_id, role, content, now),
            )
            connection.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (now, session_id),
            )
            message_id = cursor.lastrowid
            if role == "user":
                user_message_count = connection.execute(
                    "SELECT COUNT(*) FROM messages "
                    "WHERE session_id = ? AND role = 'user'",
                    (session_id,),
                ).fetchone()[0]
                if user_message_count == 1:
                    connection.execute(
                        "UPDATE sessions SET title = ? "
                        "WHERE id = ? AND title = 'New chat'",
                        (_session_title(content), session_id),
                    )
        return MessageRead(
            id=message_id,
            session_id=session_id,
            role=role,
            content=content,
            created_at=now,
        )

    def get_messages(self, session_id: str, limit: int | None = None) -> list[MessageRead]:
        query = (
            "SELECT id, session_id, role, content, created_at FROM messages "
            "WHERE session_id = ? ORDER BY id"
        )
        parameters: tuple[str | int, ...] = (session_id,)
        if limit is not None:
            query = (
                "SELECT id, session_id, role, content, created_at FROM "
                "(SELECT id, session_id, role, content, created_at FROM messages "
                "WHERE session_id = ? ORDER BY id DESC LIMIT ?) ORDER BY id"
            )
            parameters = (session_id, limit)
        with self._connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [MessageRead(**dict(row)) for row in rows]

    def get_model(self, default_model: str) -> str:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT value FROM app_settings WHERE key = 'model'"
            ).fetchone()
        return row["value"] if row else default_model

    def set_model(self, model: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO app_settings (key, value) VALUES ('model', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (model,),
            )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _session_title(first_message: str) -> str:
    title = " ".join(first_message.split())
    return title if len(title) <= 48 else f"{title[:45].rstrip()}..."
