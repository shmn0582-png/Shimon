"""Simple keyword-based auto-replies. Configure rows in the auto_replies table."""
from typing import Optional

from app import db


def match(message: str) -> Optional[str]:
    if not message:
        return None
    low = message.strip().lower()
    for row in db.get_auto_replies():
        if row["keyword"].lower() in low:
            return row["response"]
    return None
