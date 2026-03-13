"""Database query helpers for conversations and messages."""

from __future__ import annotations

from database.db import get_connection


# ------------------------------------------------------------------
# Conversations
# ------------------------------------------------------------------

def create_conversation(title: str = "New Chat") -> int:
    """Insert a new conversation and return its id."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO conversations (title) VALUES (?)", (title,)
        )
        return cursor.lastrowid


def get_conversation(conversation_id: int) -> dict | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, title, summary, created_at FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        return dict(row) if row else None


def list_conversations() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, title, summary, created_at FROM conversations ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def update_conversation_title(conversation_id: int, title: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE conversations SET title = ? WHERE id = ?",
            (title, conversation_id),
        )


def update_conversation_summary(conversation_id: int, summary: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE conversations SET summary = ? WHERE id = ?",
            (summary, conversation_id),
        )


def message_count(conversation_id: int) -> int:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE conversation_id = ?",
            (conversation_id,),
        ).fetchone()
        return row[0]


# ------------------------------------------------------------------
# Messages
# ------------------------------------------------------------------

def add_message(conversation_id: int, role: str, content: str) -> int:
    """Insert a message and return its id."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO messages (conversation_id, role, content) VALUES (?, ?, ?)",
            (conversation_id, role, content),
        )
        return cursor.lastrowid


def get_recent_messages(conversation_id: int, limit: int = 10) -> list[dict]:
    """Return the last *limit* messages for a conversation, oldest first."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, conversation_id, role, content, timestamp
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (conversation_id, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]


def get_all_messages(conversation_id: int) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, conversation_id, role, content, timestamp
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id ASC
            """,
            (conversation_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_messages_by_ids(message_ids: list[int]) -> list[dict]:
    """Fetch messages by a list of IDs, preserving the input order."""
    if not message_ids:
        return []
    placeholders = ",".join("?" for _ in message_ids)
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT id, conversation_id, role, content, timestamp
            FROM messages
            WHERE id IN ({placeholders})
            """,
            message_ids,
        ).fetchall()
        row_map = {r["id"]: dict(r) for r in rows}
        return [row_map[mid] for mid in message_ids if mid in row_map]


def get_all_message_ids() -> list[int]:
    """Return all message IDs (for reindexing)."""
    with get_connection() as conn:
        rows = conn.execute("SELECT id FROM messages ORDER BY id").fetchall()
        return [r["id"] for r in rows]


def get_messages_for_embedding(exclude_ids: set[int] | None = None) -> list[dict]:
    """Return messages not yet embedded (all messages if exclude_ids is None)."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, conversation_id, role, content FROM messages ORDER BY id"
        ).fetchall()
        results = [dict(r) for r in rows]
        if exclude_ids:
            results = [r for r in results if r["id"] not in exclude_ids]
        return results


# ------------------------------------------------------------------
# Sync
# ------------------------------------------------------------------

def get_unsynced_conversations() -> list[dict]:
    """Return conversations that have at least one unsynced message."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT DISTINCT c.id, c.title, c.summary, c.created_at
            FROM conversations c
            JOIN messages m ON m.conversation_id = c.id
            WHERE m.synced = 0
            ORDER BY c.created_at ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def get_unsynced_messages(conversation_id: int) -> list[dict]:
    """Return all unsynced messages for a conversation, oldest first."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, conversation_id, role, content, timestamp
            FROM messages
            WHERE conversation_id = ? AND synced = 0
            ORDER BY id ASC
            """,
            (conversation_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def mark_messages_synced(message_ids: list[int]) -> None:
    """Mark a batch of messages as synced."""
    if not message_ids:
        return
    placeholders = ",".join("?" for _ in message_ids)
    with get_connection() as conn:
        conn.execute(
            f"UPDATE messages SET synced = 1 WHERE id IN ({placeholders})",
            message_ids,
        )


def get_sync_stats() -> dict:
    """Return counts of total vs unsynced messages."""
    with get_connection() as conn:
        total = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        unsynced = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE synced = 0"
        ).fetchone()[0]
        return {"total_messages": total, "unsynced_messages": unsynced, "synced_messages": total - unsynced}


# ------------------------------------------------------------------
# Global memory
# ------------------------------------------------------------------

def add_memory(content: str, embedding: bytes, importance_score: float) -> int:
    """Insert a global memory entry and return its id."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO memory (content, embedding, importance_score)
            VALUES (?, ?, ?)
            """,
            (content, embedding, importance_score),
        )
        return cursor.lastrowid


def memory_exists(content: str) -> bool:
    """Return True if an identical memory entry already exists."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM memory WHERE lower(content) = lower(?) LIMIT 1",
            (content,),
        ).fetchone()
        return row is not None


def list_memories() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, content, importance_score, created_at
            FROM memory
            ORDER BY created_at DESC, id DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def get_memories_by_ids(memory_ids: list[int]) -> list[dict]:
    """Fetch memories by ID while preserving input order."""
    if not memory_ids:
        return []
    placeholders = ",".join("?" for _ in memory_ids)
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT id, content, importance_score, created_at
            FROM memory
            WHERE id IN ({placeholders})
            """,
            memory_ids,
        ).fetchall()
        row_map = {r["id"]: dict(r) for r in rows}
        return [row_map[mid] for mid in memory_ids if mid in row_map]


def get_memory_embeddings(exclude_ids: set[int] | None = None) -> list[dict]:
    """Return stored memory vectors for rebuilding the memory FAISS index."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, content, embedding, importance_score FROM memory ORDER BY id"
        ).fetchall()
        results = [dict(r) for r in rows]
        if exclude_ids:
            results = [r for r in results if r["id"] not in exclude_ids]
        return results
