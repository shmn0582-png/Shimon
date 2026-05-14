import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app import db
from app.config import settings
from app.whatsapp import send_text

log = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def _dispatch_due() -> None:
    now = datetime.now(ZoneInfo(settings.timezone))
    rows = db.due_reminders(now)
    for row in rows:
        try:
            await send_text(row["user_phone"], f"⏰ תזכורת: {row['text']}")
            db.mark_reminder_sent(row["id"])
            log.info("Sent reminder %s to %s", row["id"], row["user_phone"])
        except Exception as e:
            log.exception("Failed to send reminder %s: %s", row["id"], e)


def start() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    sched = AsyncIOScheduler(timezone=settings.timezone)
    sched.add_job(_dispatch_due, "interval", seconds=30, id="dispatch_due")
    sched.start()
    _scheduler = sched
    log.info("Scheduler started")
    return sched


def stop() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
