import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from app import auto_reply, db, scheduler
from app.config import settings
from app.parser import parse_reminder
from app.whatsapp import parse_incoming, send_text

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("shimon")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    scheduler.start()
    yield
    scheduler.stop()


app = FastAPI(title="Shimon - WhatsApp reminders", lifespan=lifespan)


@app.get("/")
async def root() -> dict[str, str]:
    return {"status": "ok", "service": "shimon"}


@app.get("/webhook", response_class=PlainTextResponse)
async def verify_webhook(
    hub_mode: str = Query("", alias="hub.mode"),
    hub_challenge: str = Query("", alias="hub.challenge"),
    hub_verify_token: str = Query("", alias="hub.verify_token"),
) -> str:
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        return hub_challenge
    raise HTTPException(status_code=403, detail="verification failed")


@app.post("/webhook")
async def receive_webhook(request: Request) -> dict[str, Any]:
    payload = await request.json()
    log.debug("Incoming payload: %s", payload)

    messages = parse_incoming(payload)
    for msg in messages:
        await _handle_incoming(msg)
    return {"status": "ok", "count": len(messages)}


async def _handle_incoming(msg: dict[str, Any]) -> None:
    from_number = msg["from_number"]
    body = msg.get("body") or ""

    db.save_message(
        wa_message_id=msg.get("wa_message_id"),
        from_number=from_number,
        to_number=msg.get("to_number"),
        direction="in",
        body=body,
    )

    if not body:
        return

    if settings.owner_phone and from_number != settings.owner_phone:
        reply = auto_reply.match(body)
        if reply:
            await _reply(from_number, reply)
        return

    low = body.strip().lower()
    if low in ("רשימה", "התזכורות שלי", "list", "/list"):
        await _send_user_reminders(from_number)
        return
    if low.startswith(("מחק ", "delete ", "/delete ")):
        await _handle_delete(from_number, low)
        return

    parsed = await parse_reminder(body)
    if parsed:
        rid = db.add_reminder(from_number, parsed.text, parsed.remind_at)
        when = parsed.remind_at.astimezone(ZoneInfo(settings.timezone))
        await _reply(
            from_number,
            f"✅ תזכורת #{rid} נקבעה ל-{when.strftime('%d/%m/%Y %H:%M')}\n"
            f"📝 {parsed.text}",
        )
        return

    reply = auto_reply.match(body)
    if reply:
        await _reply(from_number, reply)


async def _reply(to: str, body: str) -> None:
    try:
        await send_text(to, body)
        db.save_message(None, settings.whatsapp_phone_number_id, to, "out", body)
    except Exception as e:
        log.exception("Failed to reply to %s: %s", to, e)


async def _send_user_reminders(user_phone: str) -> None:
    rows = db.list_user_reminders(user_phone)
    if not rows:
        await _reply(user_phone, "אין לך תזכורות פעילות.")
        return
    tz = ZoneInfo(settings.timezone)
    lines = ["📋 התזכורות שלך:"]
    for row in rows:
        when = datetime.fromisoformat(row["remind_at"]).astimezone(tz)
        lines.append(
            f"#{row['id']} - {when.strftime('%d/%m %H:%M')} - {row['text']}"
        )
    lines.append("\nלמחיקה: 'מחק <מספר>'")
    await _reply(user_phone, "\n".join(lines))


async def _handle_delete(user_phone: str, low: str) -> None:
    parts = low.split()
    if len(parts) < 2 or not parts[1].isdigit():
        await _reply(user_phone, "פורמט: 'מחק <מספר>'")
        return
    rid = int(parts[1])
    if db.delete_reminder(rid, user_phone):
        await _reply(user_phone, f"🗑️ תזכורת #{rid} נמחקה.")
    else:
        await _reply(user_phone, f"לא נמצאה תזכורת #{rid}.")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )
