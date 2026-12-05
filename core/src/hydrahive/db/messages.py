from __future__ import annotations

import json
from typing import Any

from hydrahive.db._message_model import Message
from hydrahive.db._messages_llm import list_for_llm
from hydrahive.db._utils import now_iso, uuid7
from hydrahive.db.connection import db
from hydrahive.db import mirror


def append(
    session_id: str,
    role: str,
    content: Any,
    token_count: int | None = None,
    metadata: dict | None = None,
    message_id: str | None = None,
    created_at: str | None = None,
) -> Message:
    m = Message(
        id=message_id or uuid7(),
        session_id=session_id,
        role=role,
        content=content,
        created_at=created_at or now_iso(),
        token_count=token_count,
        metadata=metadata or {},
    )
    content_str = content if isinstance(content, str) else json.dumps(content)
    with db() as conn:
        cur = conn.execute(
            """INSERT OR IGNORE INTO messages
               (id, session_id, role, content, created_at, token_count, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (m.id, m.session_id, m.role, content_str, m.created_at,
             m.token_count,
             json.dumps(m.metadata) if m.metadata else None),
        )
        inserted = cur.rowcount > 0
        if inserted:
            conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (m.created_at, session_id),
            )
    if inserted:
        from hydrahive.db import sessions as sessions_db
        s = sessions_db.get(session_id)
        if s:
            mirror.schedule_message(m, s)
    return m


def get(message_id: str) -> Message | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    return Message.from_row(row) if row else None


def list_for_session(session_id: str, limit: int | None = None) -> list[Message]:
    sql = "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC"
    params: list = [session_id]
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    with db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [Message.from_row(r) for r in rows]


def list_tail_for_session(session_id: str, limit: int | None = None) -> list[Message]:
    """Die letzten `limit` Nachrichten in chronologischer Reihenfolge.

    Gegenstück zu `list_for_session(limit=...)`, das die ÄLTESTEN liefert. Der
    Chat lädt nur das Ende des Threads — sonst wächst jeder Reload mit der
    Sessionlänge (gemessen: 9.667 Nachrichten = 41 MB pro Aufruf)."""
    if limit is None:
        return list_for_session(session_id)
    with db() as conn:
        rows = conn.execute(
            """SELECT * FROM messages WHERE session_id = ?
               ORDER BY created_at DESC, rowid DESC LIMIT ?""",
            (session_id, limit),
        ).fetchall()
    return [Message.from_row(r) for r in reversed(rows)]


def count_for_session(session_id: str) -> int:
    with db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM messages WHERE session_id = ?", (session_id,),
        ).fetchone()
    return int(row["n"]) if row else 0


def get_latest_summary(session_id: str) -> str | None:
    """Return the most recent compaction summary text, or None."""
    with db() as conn:
        row = conn.execute(
            """SELECT content FROM messages
               WHERE session_id = ? AND role = 'compaction'
               ORDER BY created_at DESC LIMIT 1""",
            (session_id,),
        ).fetchone()
    return row["content"] if row else None


def latest_compaction_at(session_id: str) -> str | None:
    """Zeitpunkt der jüngsten Compaction einer Session, oder None."""
    with db() as conn:
        row = conn.execute(
            """SELECT created_at FROM messages
               WHERE session_id = ? AND role = 'compaction'
               ORDER BY created_at DESC LIMIT 1""",
            (session_id,),
        ).fetchone()
    return row["created_at"] if row else None


def update_metadata(message_id: str, metadata: dict) -> None:
    """Metadaten ersetzen (z. B. Lehren/Treffer der Eingabe, runner/_turn_context). Inhalt bleibt unverändert."""
    with db() as conn:
        conn.execute("UPDATE messages SET metadata = ? WHERE id = ?",
                     (json.dumps(metadata) if metadata else None, message_id))


def update_tokens(message_id: str, token_count: int) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE messages SET token_count = ? WHERE id = ?",
            (token_count, message_id),
        )


def delete(message_id: str) -> None:
    with db() as conn:
        conn.execute("DELETE FROM messages WHERE id = ?", (message_id,))


def delete_from(session_id: str, message_id: str) -> int:
    """Delete target message + all following messages (for edit+resend)."""
    with db() as conn:
        row = conn.execute(
            "SELECT created_at FROM messages WHERE id = ? AND session_id = ?",
            (message_id, session_id),
        ).fetchone()
        if not row:
            return 0
        cur = conn.execute(
            "DELETE FROM messages WHERE session_id = ? AND created_at >= ?",
            (session_id, row["created_at"]),
        )
        return cur.rowcount or 0
