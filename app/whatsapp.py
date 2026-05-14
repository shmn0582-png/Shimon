import logging
from typing import Any

import httpx

from app.config import settings

log = logging.getLogger(__name__)

GRAPH_VERSION = "v22.0"


async def send_text(to: str, body: str) -> dict[str, Any]:
    if not settings.whatsapp_access_token or not settings.whatsapp_phone_number_id:
        log.warning("WhatsApp credentials not configured; skipping send to %s", to)
        return {"skipped": True}

    url = (
        f"https://graph.facebook.com/{GRAPH_VERSION}"
        f"/{settings.whatsapp_phone_number_id}/messages"
    )
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": body},
    }

    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.post(url, json=payload, headers=headers)
        if r.status_code >= 400:
            log.error("WhatsApp send failed %s: %s", r.status_code, r.text)
        r.raise_for_status()
        return r.json()


def parse_incoming(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten Meta's webhook payload into a list of message dicts."""
    out: list[dict[str, Any]] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            messages = value.get("messages", []) or []
            for msg in messages:
                msg_type = msg.get("type")
                body = None
                if msg_type == "text":
                    body = msg.get("text", {}).get("body")
                out.append(
                    {
                        "wa_message_id": msg.get("id"),
                        "from_number": msg.get("from"),
                        "to_number": value.get("metadata", {}).get(
                            "display_phone_number"
                        ),
                        "type": msg_type,
                        "body": body,
                        "timestamp": msg.get("timestamp"),
                    }
                )
    return out
