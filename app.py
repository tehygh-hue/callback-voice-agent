"""Callback — an after-hours voice booking agent for home-services businesses.

Built for the Twilio Voice AI Hackathon (Track 1: The Voice AI Agent).
Stack: aiohttp (HTTP + WebSocket in one process), Python 3.12, no external
services required. Twilio ConversationRelay does speech-to-text and
text-to-speech; this server runs the booking dialog and persists bookings.

Endpoints
---------
GET  /                 owner dashboard (calls answered, bookings, transcripts)
GET  /api/summary      JSON summary for the dashboard
POST /voice            TwiML: connects the call to ConversationRelay -> /ws
GET  /ws               ConversationRelay WebSocket (setup / prompt / dtmf / ...)
POST /call-complete    <Connect action> callback from Twilio after the session
GET  /healthz          liveness probe
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from aiohttp import WSMsgType, web

from agent import nlu
from agent.dialog import S_ABANDONED, S_DONE, Business, BookingDialog
from agent.notify import send_booking_sms
from agent.store import Store

log = logging.getLogger("callback")
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")

ROOT = Path(__file__).parent

STORE = web.AppKey("store", Store)
BUSINESS = web.AppKey("business", Business)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def _env_bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _business() -> Business:
    return Business(
        name=os.environ.get("BUSINESS_NAME", "Harbor Plumbing & Heating"),
        area=os.environ.get("BUSINESS_AREA",
                            "the greater metro area, about 30 miles around downtown"),
        hours_text=os.environ.get("BUSINESS_HOURS", "Monday through Saturday, 8 AM to 7 PM"),
    )


def _ws_url(request: web.Request) -> str:
    override = os.environ.get("PUBLIC_WSS_URL")
    if override:
        return override
    proto = request.headers.get("X-Forwarded-Proto", request.scheme)
    host = request.headers.get("X-Forwarded-Host", request.host)
    return f"{'wss' if proto == 'https' else 'ws'}://{host}/ws"


def _twiml(ws_url: str, welcome: str) -> str:
    tts_provider = os.environ.get("TTS_PROVIDER", "ElevenLabs")
    voice = os.environ.get("TTS_VOICE", "UgBBYS2sOqTuMpoF3BR0")
    stt_provider = os.environ.get("STT_PROVIDER", "Deepgram")
    speech_model = os.environ.get("STT_MODEL", "nova-3-general")
    hints = os.environ.get(
        "STT_HINTS",
        "leak, leaking, drain, clogged, water heater, no hot water, toilet, faucet, furnace, "
        "appointment, tomorrow, morning, afternoon",
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<Response>\n"
        "  <Connect>\n"
        f"    <ConversationRelay url={quoteattr(ws_url)} "
        f"welcomeGreeting={quoteattr(welcome)} "
        f"language=\"en-US\" ttsProvider={quoteattr(tts_provider)} voice={quoteattr(voice)} "
        f"transcriptionProvider={quoteattr(stt_provider)} speechModel={quoteattr(speech_model)} "
        f"hints={quoteattr(hints)} interruptible=\"any\" dtmfDetection=\"true\" />\n"
        "  </Connect>\n"
        "</Response>\n"
    )


# ---------------------------------------------------------------------------
# Twilio request signature (HTTP webhook only; optional)
# ---------------------------------------------------------------------------

def _public_url(request: web.Request) -> str:
    """Externally visible URL, honoring the reverse proxy's forwarded headers.

    Twilio signs the URL it was configured to call (https://<host>/voice), so behind a
    TLS-terminating proxy the signature must be checked against that URL, not the
    internal http one aiohttp sees.
    """
    proto = request.headers.get("X-Forwarded-Proto", request.scheme).split(",")[0].strip() or request.scheme
    host = request.headers.get("X-Forwarded-Host", request.host).split(",")[0].strip() or request.host
    path = request.rel_url.raw_path
    query = request.rel_url.raw_query_string
    return f"{proto}://{host}{path}" + (f"?{query}" if query else "")


def _valid_twilio_signature(request: web.Request, url: str, params: dict[str, str]) -> bool:
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    if not token:
        return True
    sig = request.headers.get("X-Twilio-Signature", "")
    payload = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    expected = base64.b64encode(hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(expected, sig)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

async def healthz(_request: web.Request) -> web.Response:
    return web.json_response({"ok": True, "service": "callback-voice-agent"})


async def voice(request: web.Request) -> web.Response:
    """TwiML webhook: Twilio hits this when a call arrives on the number."""
    params = dict(await request.post()) if request.can_read_body else {}
    params = {k: v for k, v in params.items() if isinstance(v, str)}
    if _env_bool("VALIDATE_TWILIO_SIGNATURE", False):
        url = _public_url(request)
        if not _valid_twilio_signature(request, url, params):
            log.warning("Rejected /voice: bad X-Twilio-Signature")
            return web.Response(status=403, text="invalid signature")

    ws_url = _ws_url(request)
    welcome = BookingDialog(business=request.app[BUSINESS]).welcome()
    xml = _twiml(ws_url, welcome)
    log.info("Call from %s -> %s (CallSid=%s)", params.get("From"), ws_url, params.get("CallSid"))
    return web.Response(text=xml, content_type="application/xml")


async def call_complete(request: web.Request) -> web.Response:
    """<Connect action> callback: Twilio reports the session summary here."""
    try:
        data = dict(await request.post())
    except Exception:
        data = {}
    log.info("call-complete: %s", json.dumps({k: str(v)[:200] for k, v in data.items()}, ensure_ascii=False))
    return web.json_response({"ok": True})


async def websocket(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse(heartbeat=30)
    await ws.prepare(request)

    store: Store = request.app[STORE]
    business: Business = request.app[BUSINESS]
    started = time.time()
    dialog: BookingDialog | None = None
    call_sid = ""
    caller = ""
    booked: dict | None = None
    errors: list[str] = []
    turns = 0
    recorded = False

    async def finalize(outcome: str | None = None) -> None:
        nonlocal recorded
        if recorded or dialog is None:
            return
        recorded = True
        if outcome is None:
            outcome = "booked" if dialog.s.state == S_DONE else (
                "abandoned" if dialog.s.state == S_ABANDONED else "incomplete")
        call = {
            "id": uuid.uuid4().hex[:10],
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "call_sid": call_sid,
            "from": caller,
            "duration_s": round(time.time() - started, 1),
            "turns": turns,
            "outcome": outcome,
            "state": dialog.s.state,
            "booking_id": booked["id"] if booked else None,
            "service": dialog.s.service.key if dialog.s.service else None,
            "transcript": dialog.s.transcript,
            "errors": errors,
        }
        store.add_call(call)
        log.info("Call %s finished: outcome=%s turns=%d", call_sid or call["id"], outcome, turns)

    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                data = json.loads(msg.data)
            except json.JSONDecodeError:
                errors.append("bad json")
                continue
            mtype = data.get("type")

            if mtype == "setup":
                call_sid = data.get("callSid") or ""
                caller = data.get("from") or ""
                dialog = BookingDialog(
                    business=business,
                    today=datetime.now().date(),
                    now_hour=datetime.now().hour + datetime.now().minute / 60,
                    taken=store.taken_slot_keys(),
                    caller_id=caller or None,
                    call_sid=call_sid,
                )
                log.info("setup callSid=%s from=%s", call_sid, caller)

            elif mtype == "prompt":
                if dialog is None:
                    continue
                # partial prompts (last=false) are ignored: we answer on end-of-turn only
                if not data.get("last", True):
                    continue
                text = (data.get("voicePrompt") or "").strip()
                if not text:
                    continue
                turn = dialog.handle(text)
                turns += 1
                await ws.send_str(json.dumps({"type": "text", "token": turn.text, "last": True}))
                log.info("[%s] caller=%r -> agent=%r", call_sid, text[:120], turn.text[:120])
                if turn.booking:
                    booked = turn.booking
                    store.add_booking(booked)
                    try:
                        await send_booking_sms(booked, store.dir)
                    except Exception as exc:  # SMS failure never blocks the booking
                        errors.append(f"sms: {exc}")
                if turn.end:
                    handoff = json.dumps({"reasonCode": "booked" if booked else "ended",
                                          "bookingId": booked["id"] if booked else None})
                    await ws.send_str(json.dumps({"type": "end", "handoffData": handoff}))
                    await finalize()

            elif mtype == "dtmf":
                if dialog is None:
                    continue
                digit = str(data.get("digit", ""))
                # 1 = yes, 2 = no during confirmations; single-digit picks elsewhere
                mapped = {"1": "yes", "2": "no"}.get(digit, digit)
                turn = dialog.handle(mapped)
                turns += 1
                await ws.send_str(json.dumps({"type": "text", "token": turn.text, "last": True}))
                if turn.booking:
                    booked = turn.booking
                    store.add_booking(booked)
                    try:
                        await send_booking_sms(booked, store.dir)
                    except Exception as exc:
                        errors.append(f"sms: {exc}")
                if turn.end:
                    await ws.send_str(json.dumps({"type": "end", "handoffData": json.dumps({
                        "reasonCode": "booked" if booked else "ended",
                        "bookingId": booked["id"] if booked else None})}))
                    await finalize()

            elif mtype == "interrupt":
                log.info("[%s] interrupt: %s", call_sid, str(data.get("utteranceUntilInterrupt", ""))[:80])

            elif mtype == "error":
                errors.append(str(data.get("description", "unknown")))
                log.warning("[%s] ConversationRelay error: %s", call_sid, data.get("description"))

            else:
                log.debug("unknown message type: %s", mtype)
    except Exception as exc:  # connection-level failure
        errors.append(f"ws: {exc}")
        log.exception("WebSocket handler error")
    finally:
        await finalize()
        if not ws.closed:
            await ws.close()
    return ws


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

async def api_summary(request: web.Request) -> web.Response:
    return web.json_response(request.app[STORE].summary())


async def dashboard(_request: web.Request) -> web.Response:
    html = (ROOT / "static" / "dashboard.html").read_text(encoding="utf-8")
    return web.Response(text=html, content_type="text/html")


def create_app(data_dir: str | None = None) -> web.Application:
    app = web.Application()
    app[STORE] = Store(data_dir or os.environ.get("DATA_DIR", str(ROOT / "data")))
    app[BUSINESS] = _business()
    app.router.add_get("/", dashboard)
    app.router.add_get("/healthz", healthz)
    app.router.add_get("/api/summary", api_summary)
    app.router.add_post("/voice", voice)
    app.router.add_post("/call-complete", call_complete)
    app.router.add_get("/ws", websocket)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
