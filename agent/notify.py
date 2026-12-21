"""SMS confirmation via the Twilio REST API (optional in local/demo mode)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import aiohttp


def sms_body(booking: dict) -> str:
    return (
        f"{booking['name']}, your {booking['service_label']} appointment is booked for "
        f"{booking['slot_human']}. Booking {booking['id']}. Estimated ${booking['price_low']}-"
        f"${booking['price_high']} plus parts; no call-out fee. Reply to this text to change it."
    )


async def send_booking_sms(booking: dict, data_dir: str | os.PathLike) -> dict:
    """Send the confirmation SMS when Twilio creds exist; otherwise write to outbox.jsonl."""
    sid = os.environ.get("TWILIO_ACCOUNT_SID")
    token = os.environ.get("TWILIO_AUTH_TOKEN")
    from_number = os.environ.get("TWILIO_SMS_FROM") or os.environ.get("TWILIO_PHONE_NUMBER")
    to_number = booking.get("phone", "")
    body = sms_body(booking)

    record = {"to": to_number, "from": from_number, "body": body, "mode": "outbox"}
    if sid and token and from_number and to_number:
        try:
            auth = aiohttp.BasicAuth(sid, token)
            url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
            async with aiohttp.ClientSession(auth=auth) as http:
                async with http.post(url, data={"To": _e164(to_number), "From": from_number, "Body": body}) as r:
                    payload = await r.json(content_type=None)
                    record = {"to": to_number, "from": from_number, "body": body, "mode": "twilio",
                              "status": payload.get("status"), "sid": payload.get("sid"),
                              "http_status": r.status}
        except Exception as exc:  # never block the booking on an SMS failure
            record = {"to": to_number, "from": from_number, "body": body, "mode": "error", "error": str(exc)}

    outbox = Path(data_dir) / "outbox.jsonl"
    outbox.parent.mkdir(parents=True, exist_ok=True)
    with outbox.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def _e164(phone: str) -> str:
    d = "".join(ch for ch in phone if ch.isdigit())
    if len(d) == 10:
        return "+1" + d
    if len(d) == 11 and d.startswith("1"):
        return "+" + d
    return phone if phone.startswith("+") else "+" + d
