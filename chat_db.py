"""SQLite persistence layer for TechWise conversations and messages (isolated per visitor session)."""

from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
import uuid

DB_PATH = "techwise_chats.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _init_db() -> None:
    with closing(_connect()) as conn, conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL DEFAULT 'legacy',
                title TEXT NOT NULL,
                category TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                build_json TEXT,
                is_error INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );
        """)
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(conversations)").fetchall()]
        if "user_id" not in cols:
            conn.execute("ALTER TABLE conversations ADD COLUMN user_id TEXT NOT NULL DEFAULT 'legacy'")


_init_db()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_conversation(title: str, category: str | None = None, user_id: str = "default") -> str:
    conv_id = uuid.uuid4().hex[:12]
    now = _now()
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO conversations (id, user_id, title, category, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (conv_id, user_id, title.strip() or "New chat", category, now, now),
        )
    return conv_id


def update_conversation_title(conv_id: str, title: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
            (title.strip(), _now(), conv_id),
        )


def add_message(
    conv_id: str,
    role: str,
    content: str,
    build: dict | None = None,
    is_error: bool = False,
) -> None:
    now = _now()
    build_json = json.dumps(build, ensure_ascii=False) if build else None
    with closing(_connect()) as conn, conn:
        conn.execute(
            """INSERT INTO messages (conversation_id, role, content, build_json, is_error, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (conv_id, role, content, build_json, int(is_error), now),
        )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))


def pop_last_two_messages(conv_id: str) -> None:
    """Removes the last failed assistant reply and user prompt on retry."""
    with closing(_connect()) as conn, conn:
        conn.execute(
            """DELETE FROM messages WHERE id IN (
                   SELECT id FROM messages WHERE conversation_id = ?
                   ORDER BY id DESC LIMIT 2
               )""",
            (conv_id,),
        )


def list_conversations(user_id: str, limit: int = 12) -> list[dict]:
    with closing(_connect()) as conn, conn:
        rows = conn.execute(
            "SELECT id, title, category, updated_at FROM conversations WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def get_messages(conv_id: str, user_id: str) -> list[dict]:
    with closing(_connect()) as conn, conn:
        rows = conn.execute(
            """SELECT m.role, m.content, m.build_json, m.is_error
               FROM messages m
               JOIN conversations c ON c.id = m.conversation_id
               WHERE m.conversation_id = ? AND c.user_id = ?
               ORDER BY m.id ASC""",
            (conv_id, user_id),
        ).fetchall()
    return [
        {
            "role": r["role"],
            "content": r["content"],
            "build": json.loads(r["build_json"]) if r["build_json"] else None,
            "error": bool(r["is_error"]),
        }
        for r in rows
    ]


def delete_conversation(conv_id: str, user_id: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM conversations WHERE id = ? AND user_id = ?", (conv_id, user_id))

def get_user_context_summary(user_id: str, exclude_conv_id: str | None = None, limit: int = 3) -> str:
    """Builds a brief summary of the user's past chats/builds for long-term context."""
    with closing(_connect()) as conn, conn:
        rows = conn.execute(
            """SELECT id, title, category FROM conversations
               WHERE user_id = ? AND (? IS NULL OR id != ?)
               ORDER BY updated_at DESC LIMIT ?""",
            (user_id, exclude_conv_id, exclude_conv_id, limit),
        ).fetchall()

        notes = []
        for r in rows:
            msgs = conn.execute(
                "SELECT role, content, build_json FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT 4",
                (r["id"],),
            ).fetchall()
            build_info = ""
            last_user = ""
            for m in msgs:
                if not build_info and m["build_json"]:
                    b = json.loads(m["build_json"])
                    if "parts" in b:
                        parts = ", ".join(f"{k}:{p}" for k, p, _, _ in b["parts"][:4])
                        build_info = f" (Built: {parts})"
                if not last_user and m["role"] == "user":
                    last_user = m["content"][:80]
            notes.append(f"- Past chat '{r['title']}': {last_user}{build_info}")

    return "\n".join(notes)