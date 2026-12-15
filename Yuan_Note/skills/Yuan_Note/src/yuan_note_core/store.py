"""SQLite persistence for Yuan_Note."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator


def to_utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_utc(value: str) -> datetime:
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _json_loads(value: str | None, fallback: Any) -> Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return fallback


class YuanNoteStore:
    """Thread-safe SQLite-backed note and meeting store."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._lock = threading.RLock()
        self._memory_connection: sqlite3.Connection | None = None
        if self.path == ":memory:":
            self._memory_connection = sqlite3.connect(
                ":memory:", check_same_thread=False
            )
            self._memory_connection.row_factory = sqlite3.Row
            self._memory_connection.execute("PRAGMA foreign_keys = ON")
        else:
            db_path = Path(self.path)
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def close(self) -> None:
        with self._lock:
            if self._memory_connection is not None:
                self._memory_connection.close()
                self._memory_connection = None

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if self._memory_connection is not None:
            connection = self._memory_connection
            try:
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            return

        connection = sqlite3.connect(self.path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._lock, self._connection() as connection:
            if self._memory_connection is None:
                connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id TEXT UNIQUE,
                    task TEXT NOT NULL,
                    original_text TEXT NOT NULL,
                    due_at TEXT,
                    due_display TEXT NOT NULL DEFAULT '未设置时间',
                    priority TEXT NOT NULL DEFAULT 'normal',
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    source TEXT NOT NULL DEFAULT 'robot',
                    speaker TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    reminded_at TEXT,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_notes_status_due
                    ON notes(status, reminded_at, due_at);
                CREATE INDEX IF NOT EXISTS idx_notes_created
                    ON notes(created_at DESC);

                CREATE TABLE IF NOT EXISTS meetings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id TEXT UNIQUE,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    decisions_json TEXT NOT NULL DEFAULT '[]',
                    action_items_json TEXT NOT NULL DEFAULT '[]',
                    participants_json TEXT NOT NULL DEFAULT '[]',
                    transcript_json TEXT NOT NULL DEFAULT '[]',
                    source TEXT NOT NULL DEFAULT 'robot',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_meetings_created
                    ON meetings(created_at DESC);
                """
            )

    def _note_from_row(self, row: sqlite3.Row, now: datetime) -> dict[str, Any]:
        due_at = row["due_at"]
        is_overdue = False
        if row["status"] == "pending" and due_at:
            try:
                is_overdue = parse_utc(due_at) <= now.astimezone(timezone.utc)
            except ValueError:
                is_overdue = False
        return {
            "id": row["id"],
            "client_id": row["client_id"],
            "task": row["task"],
            "original_text": row["original_text"],
            "due_at": due_at,
            "due_display": row["due_display"],
            "priority": row["priority"],
            "tags": _json_loads(row["tags_json"], []),
            "source": row["source"],
            "speaker": row["speaker"],
            "status": row["status"],
            "reminded_at": row["reminded_at"],
            "created_at": row["created_at"],
            "completed_at": row["completed_at"],
            "is_overdue": is_overdue,
        }

    def _meeting_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "client_id": row["client_id"],
            "title": row["title"],
            "summary": row["summary"],
            "decisions": _json_loads(row["decisions_json"], []),
            "action_items": _json_loads(row["action_items_json"], []),
            "participants": _json_loads(row["participants_json"], []),
            "transcript": _json_loads(row["transcript_json"], []),
            "source": row["source"],
            "created_at": row["created_at"],
        }

    def get_note_by_client_id(self, client_id: str) -> dict[str, Any] | None:
        if not client_id:
            return None
        with self._lock, self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM notes WHERE client_id = ?", (client_id,)
            ).fetchone()
        if row is None:
            return None
        return self._note_from_row(row, datetime.now(timezone.utc))

    def create_note(
        self,
        *,
        task: str,
        original_text: str,
        due_at_utc: str | None,
        due_display: str,
        priority: str,
        tags: list[str],
        source: str,
        speaker: str,
        client_id: str | None,
        now: datetime,
    ) -> tuple[dict[str, Any], bool]:
        now_utc = now.astimezone(timezone.utc)
        with self._lock, self._connection() as connection:
            if client_id:
                existing = connection.execute(
                    "SELECT * FROM notes WHERE client_id = ?", (client_id,)
                ).fetchone()
                if existing is not None:
                    return self._note_from_row(existing, now_utc), False
            try:
                cursor = connection.execute(
                    """
                    INSERT INTO notes (
                        client_id, task, original_text, due_at, due_display,
                        priority, tags_json, source, speaker, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                    """,
                    (
                        client_id or None,
                        task,
                        original_text,
                        due_at_utc,
                        due_display,
                        priority,
                        json.dumps(tags, ensure_ascii=False),
                        source,
                        speaker,
                        to_utc_iso(now_utc),
                    ),
                )
            except sqlite3.IntegrityError:
                if not client_id:
                    raise
                existing = connection.execute(
                    "SELECT * FROM notes WHERE client_id = ?", (client_id,)
                ).fetchone()
                if existing is None:
                    raise
                return self._note_from_row(existing, now_utc), False
            row = connection.execute(
                "SELECT * FROM notes WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        return self._note_from_row(row, now_utc), True

    def get_note(self, note_id: int, now: datetime) -> dict[str, Any] | None:
        with self._lock, self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM notes WHERE id = ?", (note_id,)
            ).fetchone()
        return self._note_from_row(row, now) if row is not None else None

    def list_notes(self, status: str, now: datetime) -> list[dict[str, Any]]:
        now_utc = now.astimezone(timezone.utc)
        now_iso = to_utc_iso(now_utc)
        with self._lock, self._connection() as connection:
            if status == "pending":
                rows = connection.execute(
                    """
                    SELECT * FROM notes
                    WHERE status = 'pending'
                    ORDER BY CASE WHEN due_at IS NULL THEN 1 ELSE 0 END,
                             due_at ASC, created_at DESC, id DESC
                    """
                ).fetchall()
            elif status == "completed":
                rows = connection.execute(
                    """
                    SELECT * FROM notes
                    WHERE status = 'completed'
                    ORDER BY completed_at DESC, id DESC
                    """
                ).fetchall()
            elif status == "due":
                rows = connection.execute(
                    """
                    SELECT * FROM notes
                    WHERE status = 'pending' AND due_at IS NOT NULL AND due_at <= ?
                    ORDER BY due_at ASC, id ASC
                    """,
                    (now_iso,),
                ).fetchall()
            elif status == "all":
                rows = connection.execute(
                    """
                    SELECT * FROM notes
                    ORDER BY CASE WHEN status = 'pending' THEN 0 ELSE 1 END,
                             CASE WHEN due_at IS NULL THEN 1 ELSE 0 END,
                             due_at ASC, created_at DESC, id DESC
                    """
                ).fetchall()
            else:
                raise ValueError(f"unsupported status: {status}")
        return [self._note_from_row(row, now_utc) for row in rows]

    def complete_note(
        self, note_id: int, completed: bool, now: datetime
    ) -> dict[str, Any] | None:
        now_utc = now.astimezone(timezone.utc)
        with self._lock, self._connection() as connection:
            if completed:
                connection.execute(
                    """
                    UPDATE notes
                    SET status = 'completed', completed_at = COALESCE(completed_at, ?)
                    WHERE id = ?
                    """,
                    (to_utc_iso(now_utc), note_id),
                )
            else:
                connection.execute(
                    """
                    UPDATE notes
                    SET status = 'pending', completed_at = NULL
                    WHERE id = ?
                    """,
                    (note_id,),
                )
            row = connection.execute(
                "SELECT * FROM notes WHERE id = ?", (note_id,)
            ).fetchone()
        return self._note_from_row(row, now_utc) if row is not None else None

    def mark_reminded(
        self, note_id: int, now: datetime
    ) -> tuple[dict[str, Any] | None, bool]:
        now_utc = now.astimezone(timezone.utc)
        with self._lock, self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM notes WHERE id = ?", (note_id,)
            ).fetchone()
            if row is None:
                return None, False
            if row["reminded_at"]:
                return self._note_from_row(row, now_utc), False
            connection.execute(
                "UPDATE notes SET reminded_at = ? WHERE id = ? AND reminded_at IS NULL",
                (to_utc_iso(now_utc), note_id),
            )
            updated = connection.execute(
                "SELECT * FROM notes WHERE id = ?", (note_id,)
            ).fetchone()
        return self._note_from_row(updated, now_utc), True

    def due_notes(self, at: datetime) -> list[dict[str, Any]]:
        at_utc = at.astimezone(timezone.utc)
        with self._lock, self._connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM notes
                WHERE status = 'pending'
                  AND reminded_at IS NULL
                  AND due_at IS NOT NULL
                  AND due_at <= ?
                ORDER BY due_at ASC, id ASC
                """,
                (to_utc_iso(at_utc),),
            ).fetchall()
        return [self._note_from_row(row, at_utc) for row in rows]

    def overview(self, now: datetime) -> dict[str, Any]:
        now_utc = now.astimezone(timezone.utc)
        now_iso = to_utc_iso(now_utc)
        soon_iso = to_utc_iso(now_utc + timedelta(hours=24))
        with self._lock, self._connection() as connection:
            pending = connection.execute(
                "SELECT COUNT(*) FROM notes WHERE status = 'pending'"
            ).fetchone()[0]
            overdue = connection.execute(
                """
                SELECT COUNT(*) FROM notes
                WHERE status = 'pending' AND due_at IS NOT NULL AND due_at <= ?
                """,
                (now_iso,),
            ).fetchone()[0]
            due_soon = connection.execute(
                """
                SELECT COUNT(*) FROM notes
                WHERE status = 'pending'
                  AND due_at IS NOT NULL AND due_at > ? AND due_at <= ?
                """,
                (now_iso, soon_iso),
            ).fetchone()[0]
            completed = connection.execute(
                "SELECT COUNT(*) FROM notes WHERE status = 'completed'"
            ).fetchone()[0]
            meetings = connection.execute(
                "SELECT COUNT(*) FROM meetings"
            ).fetchone()[0]
            next_row = connection.execute(
                """
                SELECT * FROM notes
                WHERE status = 'pending' AND due_at IS NOT NULL
                ORDER BY due_at ASC, id ASC LIMIT 1
                """
            ).fetchone()
        return {
            "pending": pending,
            "overdue": overdue,
            "due_soon": due_soon,
            "completed": completed,
            "meetings": meetings,
            "next_due": self._note_from_row(next_row, now_utc) if next_row else None,
        }

    def get_meeting_by_client_id(self, client_id: str) -> dict[str, Any] | None:
        if not client_id:
            return None
        with self._lock, self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM meetings WHERE client_id = ?", (client_id,)
            ).fetchone()
        return self._meeting_from_row(row) if row is not None else None

    def create_meeting(
        self,
        *,
        title: str,
        summary: str,
        decisions: list[str],
        action_items: list[dict[str, Any]],
        participants: list[str],
        transcript: list[dict[str, str]],
        source: str,
        client_id: str | None,
        now: datetime,
    ) -> tuple[dict[str, Any], bool]:
        with self._lock, self._connection() as connection:
            if client_id:
                existing = connection.execute(
                    "SELECT * FROM meetings WHERE client_id = ?", (client_id,)
                ).fetchone()
                if existing is not None:
                    return self._meeting_from_row(existing), False
            try:
                cursor = connection.execute(
                    """
                    INSERT INTO meetings (
                        client_id, title, summary, decisions_json,
                        action_items_json, participants_json, transcript_json,
                        source, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        client_id or None,
                        title,
                        summary,
                        json.dumps(decisions, ensure_ascii=False),
                        json.dumps(action_items, ensure_ascii=False),
                        json.dumps(participants, ensure_ascii=False),
                        json.dumps(transcript, ensure_ascii=False),
                        source,
                        to_utc_iso(now),
                    ),
                )
            except sqlite3.IntegrityError:
                if not client_id:
                    raise
                existing = connection.execute(
                    "SELECT * FROM meetings WHERE client_id = ?", (client_id,)
                ).fetchone()
                if existing is None:
                    raise
                return self._meeting_from_row(existing), False
            row = connection.execute(
                "SELECT * FROM meetings WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        return self._meeting_from_row(row), True

    def list_meetings(self) -> list[dict[str, Any]]:
        with self._lock, self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM meetings ORDER BY created_at DESC, id DESC"
            ).fetchall()
        return [self._meeting_from_row(row) for row in rows]
