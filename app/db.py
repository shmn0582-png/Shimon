import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator, Optional

from app.config import settings


SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wa_message_id TEXT UNIQUE,
    from_number TEXT NOT NULL,
    to_number TEXT,
    direction TEXT NOT NULL,           -- 'in' | 'out'
    body TEXT,
    received_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_phone TEXT NOT NULL,
    text TEXT NOT NULL,
    remind_at TEXT NOT NULL,           -- ISO 8601
    sent INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auto_replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword TEXT NOT NULL,
    response TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_reminders_pending
    ON reminders(sent, remind_at);
"""


@contextmanager
def conn() -> Iterator[sqlite3.Connection]:
    c = sqlite3.connect(settings.db_path)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db() -> None:
    with conn() as c:
        c.executescript(SCHEMA)


def save_message(
    wa_message_id: Optional[str],
    from_number: str,
    to_number: Optional[str],
    direction: str,
    body: Optional[str],
) -> None:
    with conn() as c:
        c.execute(
            """INSERT OR IGNORE INTO messages
               (wa_message_id, from_number, to_number, direction, body, received_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                wa_message_id,
                from_number,
                to_number,
                direction,
                body,
                datetime.now(timezone.utc).isoformat(),
            ),
        )


def add_reminder(user_phone: str, text: str, remind_at: datetime) -> int:
    with conn() as c:
        cur = c.execute(
            """INSERT INTO reminders (user_phone, text, remind_at, created_at)
               VALUES (?, ?, ?, ?)""",
            (user_phone, text, remind_at.isoformat(), datetime.now(timezone.utc).isoformat()),
        )
        return cur.lastrowid


def due_reminders(now: datetime) -> list[sqlite3.Row]:
    with conn() as c:
        cur = c.execute(
            """SELECT * FROM reminders
               WHERE sent = 0 AND remind_at <= ?
               ORDER BY remind_at ASC""",
            (now.isoformat(),),
        )
        return cur.fetchall()


def mark_reminder_sent(reminder_id: int) -> None:
    with conn() as c:
        c.execute("UPDATE reminders SET sent = 1 WHERE id = ?", (reminder_id,))


def list_user_reminders(user_phone: str) -> list[sqlite3.Row]:
    with conn() as c:
        cur = c.execute(
            """SELECT * FROM reminders
               WHERE user_phone = ? AND sent = 0
               ORDER BY remind_at ASC""",
            (user_phone,),
        )
        return cur.fetchall()


def delete_reminder(reminder_id: int, user_phone: str) -> bool:
    with conn() as c:
        cur = c.execute(
            "DELETE FROM reminders WHERE id = ? AND user_phone = ?",
            (reminder_id, user_phone),
        )
        return cur.rowcount > 0


def get_auto_replies() -> list[sqlite3.Row]:
    with conn() as c:
        cur = c.execute(
            "SELECT * FROM auto_replies WHERE enabled = 1"
        )
        return cur.fetchall()
