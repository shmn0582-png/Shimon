"""
Reminder parser.

Tries Claude first if ANTHROPIC_API_KEY is set, otherwise falls back
to a regex-based Hebrew/English parser that handles the most common
patterns ("מחר ב-10", "בעוד שעה", "ב-15:30", "תזכיר לי בעוד 2 דקות לקנות לחם").
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from app.config import settings

log = logging.getLogger(__name__)


@dataclass
class ParsedReminder:
    text: str
    remind_at: datetime  # tz-aware


REMINDER_TRIGGERS = (
    "תזכיר",
    "תזכר",
    "תזכורת",
    "remind",
    "reminder",
)


def looks_like_reminder(message: str) -> bool:
    low = message.strip().lower()
    return any(t in low for t in REMINDER_TRIGGERS)


HEBREW_NUMBERS = {
    "אחת": 1, "אחד": 1, "שתיים": 2, "שניים": 2, "שתי": 2, "שני": 2,
    "שלוש": 3, "שלושה": 3, "ארבע": 4, "ארבעה": 4, "חמש": 5, "חמישה": 5,
    "שש": 6, "שישה": 6, "שבע": 7, "שבעה": 7, "שמונה": 8,
    "תשע": 9, "תשעה": 9, "עשר": 10, "עשרה": 10,
}


def _now() -> datetime:
    return datetime.now(ZoneInfo(settings.timezone))


def _extract_number(token: str) -> Optional[int]:
    if token.isdigit():
        return int(token)
    return HEBREW_NUMBERS.get(token)


_RELATIVE_RE = re.compile(
    r"בעוד\s+(?:(\S+)\s+)?(דקות|דקה|שעתיים|שעות|שעה|יומיים|ימים|יום)"
)


def _parse_relative(message: str, now: datetime) -> Optional[datetime]:
    # "בעוד 5 דקות", "בעוד שעה", "בעוד 2 שעות", "בעוד שעתיים", "בעוד חצי שעה"
    m = _RELATIVE_RE.search(message)
    if not m:
        return None
    qty_token, unit = m.group(1), m.group(2)

    if unit in ("שעתיים", "יומיים"):
        qty: float = 2
    elif qty_token is None:
        qty = 1
    elif qty_token == "חצי":
        qty = 0.5
    else:
        qty = _extract_number(qty_token) or 1

    if "דק" in unit:
        return now + timedelta(minutes=qty)
    if "שע" in unit:
        return now + timedelta(hours=qty)
    return now + timedelta(days=qty)


def _parse_clock_time(message: str, now: datetime) -> Optional[datetime]:
    # "ב-15:30", "ב 8:00", "בשעה 9", "ב-10"
    m = re.search(r"ב(?:שעה\s*|-|\s)\s*(\d{1,2})(?::(\d{2}))?", message)
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None

    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if "מחר" in message:
        target += timedelta(days=1)
    elif "מחרתיים" in message:
        target += timedelta(days=2)
    elif target <= now:
        target += timedelta(days=1)
    return target


def _strip_prefix(message: str) -> str:
    text = message
    for trigger in REMINDER_TRIGGERS:
        text = re.sub(rf"^\s*{trigger}\s+(לי\s+)?", "", text, flags=re.IGNORECASE)
    return text.strip()


def _regex_parse(message: str) -> Optional[ParsedReminder]:
    now = _now()
    when = _parse_relative(message, now) or _parse_clock_time(message, now)
    if not when:
        return None

    body = _strip_prefix(message)
    body = _RELATIVE_RE.sub("", body)
    body = re.sub(r"ב(?:שעה\s*|-|\s)\s*\d{1,2}(?::\d{2})?", "", body)
    body = re.sub(r"\b(מחר|מחרתיים|היום)\b", "", body)
    body = re.sub(r"\s+", " ", body).strip(" ,.-")
    if not body:
        body = message.strip()
    return ParsedReminder(text=body, remind_at=when)


async def _claude_parse(message: str) -> Optional[ParsedReminder]:
    if not settings.anthropic_api_key:
        return None
    try:
        from anthropic import AsyncAnthropic
    except ImportError:
        log.warning("anthropic package not installed; using regex parser only")
        return None

    client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    now = _now()
    system = (
        "You extract reminder details from a Hebrew or English user message. "
        "Return ONLY a compact JSON object: "
        '{"is_reminder": bool, "text": str, "remind_at": ISO8601 string with timezone}. '
        f"Current time is {now.isoformat()} ({settings.timezone}). "
        "If the user did not request a reminder or no time can be inferred, "
        'return {"is_reminder": false}. '
        "The 'text' field should be a short reminder body without 'תזכיר לי' "
        "and without time phrases."
    )

    try:
        resp = await client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=300,
            system=system,
            messages=[{"role": "user", "content": message}],
        )
    except Exception as e:
        log.exception("Claude parsing failed: %s", e)
        return None

    raw = "".join(
        b.text for b in resp.content if getattr(b, "type", None) == "text"
    ).strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        log.warning("Claude returned non-JSON: %s", raw)
        return None

    if not data.get("is_reminder"):
        return None

    text = (data.get("text") or "").strip()
    when_str = data.get("remind_at")
    if not text or not when_str:
        return None

    try:
        when = datetime.fromisoformat(when_str)
    except ValueError:
        return None

    if when.tzinfo is None:
        when = when.replace(tzinfo=ZoneInfo(settings.timezone))
    return ParsedReminder(text=text, remind_at=when)


async def parse_reminder(message: str) -> Optional[ParsedReminder]:
    if not looks_like_reminder(message):
        return None

    if settings.anthropic_api_key:
        result = await _claude_parse(message)
        if result:
            return result

    return _regex_parse(message)
