"""SQLite storage for Claude Connect."""

import logging
import aiosqlite
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

from config import config

logger = logging.getLogger(__name__)


class Storage:
    """Manages SQLite database for conversation history."""

    def __init__(self):
        self.db_path = config.db_path
        self._db: Optional[aiosqlite.Connection] = None
        self.current_session_id: Optional[int] = None

    async def connect(self):
        """Connect to database and initialize schema."""
        # Ensure parent directory exists
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._db = await aiosqlite.connect(str(self.db_path))
        self._db.row_factory = aiosqlite.Row

        await self._create_tables()
        await self._cleanup_old_messages()

        logger.info(f"Connected to database: {self.db_path}")

    async def _create_tables(self):
        """Create database tables if they do not exist."""
        await self._db.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                metadata TEXT
            )
        """)

        await self._db.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                timestamp TEXT NOT NULL,
                message_type TEXT NOT NULL,
                direction TEXT NOT NULL,
                content TEXT NOT NULL,
                message_id INTEGER,
                FOREIGN KEY (session_id) REFERENCES sessions (id)
            )
        """)

        await self._db.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_session
            ON messages(session_id, timestamp DESC)
        """)

        await self._db.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_id
            ON messages(message_id)
        """)

        await self._db.commit()

    async def _cleanup_old_messages(self):
        """Delete messages older than retention period."""
        cutoff_date = datetime.now() - timedelta(days=config.history_retention_days)
        cutoff_str = cutoff_date.isoformat()

        cursor = await self._db.execute(
            'DELETE FROM messages WHERE timestamp < ?',
            (cutoff_str,)
        )
        deleted = cursor.rowcount
        await self._db.commit()

        if deleted > 0:
            logger.info(f"Cleaned up {deleted} old messages")

        # Also end old active sessions
        await self._db.execute("""
            UPDATE sessions
            SET status = 'ended', ended_at = ?
            WHERE status = 'active' AND started_at < ?
        """, (datetime.now().isoformat(), cutoff_str))
        await self._db.commit()

    async def start_session(self, metadata: Optional[Dict[str, Any]] = None) -> int:
        """Start a new session."""
        import json

        cursor = await self._db.execute("""
            INSERT INTO sessions (started_at, status, metadata)
            VALUES (?, 'active', ?)
        """, (
            datetime.now().isoformat(),
            json.dumps(metadata) if metadata else None
        ))
        await self._db.commit()

        self.current_session_id = cursor.lastrowid
        logger.info(f"Started session {self.current_session_id}")
        return self.current_session_id

    async def end_session(self, session_id: Optional[int] = None):
        """End a session."""
        if session_id is None:
            session_id = self.current_session_id

        if session_id is None:
            return

        await self._db.execute("""
            UPDATE sessions
            SET status = 'ended', ended_at = ?
            WHERE id = ?
        """, (datetime.now().isoformat(), session_id))
        await self._db.commit()

        logger.info(f"Ended session {session_id}")

        if session_id == self.current_session_id:
            self.current_session_id = None

    async def log_message(
        self,
        message_type: str,
        direction: str,
        content: str,
        message_id: Optional[int] = None,
        session_id: Optional[int] = None
    ):
        """Log a message to the database.

        Args:
            message_type: Type of message (prompt, chunk, key, etc.)
            direction: 'in' for user input, 'out' for Claude output
            content: Message content
            message_id: Optional message ID for chunks
            session_id: Session ID (uses current if None)
        """
        if session_id is None:
            session_id = self.current_session_id

        if session_id is None:
            logger.warning("No active session, cannot log message")
            return

        await self._db.execute("""
            INSERT INTO messages (session_id, timestamp, message_type, direction, content, message_id)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            session_id,
            datetime.now().isoformat(),
            message_type,
            direction,
            content,
            message_id
        ))
        await self._db.commit()

    async def get_history(
        self,
        session_id: Optional[int] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Get message history.

        Args:
            session_id: Session ID (all sessions if None)
            limit: Maximum number of messages
            offset: Pagination offset

        Returns:
            List of message dictionaries
        """
        if session_id is not None:
            cursor = await self._db.execute("""
                SELECT * FROM messages
                WHERE session_id = ?
                ORDER BY timestamp DESC
                LIMIT ? OFFSET ?
            """, (session_id, limit, offset))
        else:
            cursor = await self._db.execute("""
                SELECT * FROM messages
                ORDER BY timestamp DESC
                LIMIT ? OFFSET ?
            """, (limit, offset))

        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def get_sessions(
        self,
        limit: int = 50,
        offset: int = 0,
        status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get sessions.

        Args:
            limit: Maximum number of sessions
            offset: Pagination offset
            status: Filter by status ('active' or 'ended')

        Returns:
            List of session dictionaries
        """
        if status:
            cursor = await self._db.execute("""
                SELECT * FROM sessions
                WHERE status = ?
                ORDER BY started_at DESC
                LIMIT ? OFFSET ?
            """, (status, limit, offset))
        else:
            cursor = await self._db.execute("""
                SELECT * FROM sessions
                ORDER BY started_at DESC
                LIMIT ? OFFSET ?
            """, (limit, offset))

        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def get_session_messages(
        self,
        session_id: int,
        limit: int = 1000
    ) -> List[Dict[str, Any]]:
        """Get all messages for a session."""
        cursor = await self._db.execute("""
            SELECT * FROM messages
            WHERE session_id = ?
            ORDER BY timestamp ASC
            LIMIT ?
        """, (session_id, limit))

        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def search_messages(
        self,
        query: str,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Search messages by content."""
        cursor = await self._db.execute("""
            SELECT m.*, s.started_at as session_start
            FROM messages m
            JOIN sessions s ON m.session_id = s.id
            WHERE m.content LIKE ?
            ORDER BY m.timestamp DESC
            LIMIT ?
        """, (f'%{query}%', limit))

        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def close(self):
        """Close database connection."""
        if self._db:
            await self._db.close()
            self._db = None
            logger.info("Database connection closed")


# Singleton instance
storage = Storage()
