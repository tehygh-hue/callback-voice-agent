#!/usr/bin/env python3
"""Replay a full inbound call against the local server and write demo evidence.

Usage:  python3 scripts/simulate_call.py [--data-dir demo_data]
Output: docs/sample_twiml.xml, docs/demo_transcript.md, docs/sample_booking.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from aiohttp import ClientSession, web

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app as app_module  # noqa: E402

SCRIPT = [
    "Hi, my kitchen sink is leaking under the cabinet.",
    "It's pretty urgent, water is pooling on the floor.",
    "Tomorrow morning would be great.",
    "The first one, please.",
    "My name is Jane Doe.",
    "Yes, that's the best number.",
    "12 Harbor Street, Seattle.",
    "Yes, that's all correct.",
]


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default=str(ROOT / "demo_data"))
    args = parser.parse_args()
    data_dir = Path(args.data_dir)
    if data_dir.exists():
        for f in data_dir.glob("*.jsonl"):
            f.unlink()
    data_dir.mkdir(parents=True, exist_ok=True)

    application = app_module.create_app(str(data_dir))
    runner = web.AppRunner(application)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 8123)
    await site.start()

    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)

    try:
        async with ClientSession() as http:
            # 1) TwiML webhook
            async with http.post("http://127.0.0.1:8123/voice",
                                 data={"From": "+12065550142", "To": "+12065550199",
                                       "CallSid": "CA-demo-0001"}) as r:
                twiml = await r.text()
            (docs / "sample_twiml.xml").write_text(twiml, encoding="utf-8")

            # 2) ConversationRelay WebSocket call
            ws = await http.ws_connect("http://127.0.0.1:8123/ws")
            await ws.send_json({
                "type": "setup", "sessionId": "VX00000000000000000000000000000001",
                "accountSid": "ACXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX", "callSid": "CA-demo-0001",
                "from": "+12065550142", "to": "+12065550199", "callType": "PSTN",
                "direction": "inbound", "callStatus": "RINGING", "customParameters": {},
            })
            rows = []
            greeting = ("Thanks for calling Harbor Plumbing & Heating after hours. I can take down your "
                        "details and book a technician for you right now. What's going on — a leak, a clogged "
                        "drain, water heater, toilet, or something else?")
            rows.append(("Agent (welcomeGreeting)", greeting))
            for utterance in SCRIPT:
                await ws.send_json({"type": "prompt", "voicePrompt": utterance, "last": True, "lang": "en-US"})
                msg = await asyncio.wait_for(ws.receive_json(), timeout=5)
                if msg.get("type") == "text":
                    rows.append(("Caller", utterance))
                    rows.append(("Agent", msg["token"]))
                    last = msg["token"]
                if utterance == SCRIPT[-1]:
                    end = await asyncio.wait_for(ws.receive_json(), timeout=5)
                    rows.append(("System", f"ConversationRelay end message → handoffData={end.get('handoffData')}"))
            await ws.close()
            await asyncio.sleep(0.2)

            # 3) summary
            async with http.get("http://127.0.0.1:8123/api/summary") as r:
                summary = await r.json()
    finally:
        await runner.cleanup()

    # write transcript markdown
    lines = ["# Demo call transcript (simulated ConversationRelay session)", "",
             f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} · CallSid CA-demo-0001 · from +1 206-555-0142", "",
             "| # | Speaker | Utterance |", "| --- | --- | --- |"]
    for i, (who, text) in enumerate(rows, 1):
        lines.append(f"| {i} | {who} | {text.replace('|', '/')} |")
    lines += ["", "## Booking created", "", "```json",
              json.dumps(summary["recent_bookings"][0] if summary["recent_bookings"] else {}, ensure_ascii=False, indent=2),
              "```", "", "## Metrics (this demo run)", "", "```json",
              json.dumps({k: summary[k] for k in ("calls_answered", "bookings", "booked_calls", "booking_rate")}, indent=2),
              "```"]
    (docs / "demo_transcript.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (docs / "sample_booking.json").write_text(
        json.dumps(summary["recent_bookings"][0] if summary["recent_bookings"] else {}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"OK — {len(rows)} lines written to docs/demo_transcript.md; bookings={summary['bookings']}")
    print(json.dumps({k: summary[k] for k in ("calls_answered", "bookings", "booking_rate")}))


if __name__ == "__main__":
    asyncio.run(main())
