"""End-to-end test: HTTP TwiML webhook + ConversationRelay WebSocket call.

Simulates exactly what Twilio sends to the server over a real WebSocket, runs a
full booking call, and checks the persisted booking, call log, SMS outbox and
the dashboard JSON API.
"""

import asyncio
import base64
import hashlib
import hmac
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

import app as app_module


def _read_jsonl(path: Path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class E2ETests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        self.client = TestClient(TestServer(app_module.create_app(str(self.data_dir))))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        self.tmp.cleanup()

    # ------------------------------------------------------------------
    async def test_voice_webhook_returns_conversation_relay_twiml(self):
        r = await self.client.post("/voice", data={"From": "+12065550142", "To": "+12065550199",
                                                   "CallSid": "CA123"})
        self.assertEqual(r.status, 200)
        self.assertIn("application/xml", r.headers["Content-Type"])
        body = await r.text()
        root = ET.fromstring(body)  # must be well-formed TwiML
        self.assertEqual(root.tag, "Response")
        relay = root.find("./Connect/ConversationRelay")
        self.assertIsNotNone(relay)
        self.assertTrue(relay.attrib["url"].endswith("/ws"))
        self.assertTrue(relay.attrib["welcomeGreeting"].startswith("Thanks for calling Harbor Plumbing"))
        self.assertEqual(relay.attrib["language"], "en-US")

    async def test_voice_signature_uses_forwarded_https_url(self):
        token = "test-auth-token"
        os.environ["VALIDATE_TWILIO_SIGNATURE"] = "true"
        os.environ["TWILIO_AUTH_TOKEN"] = token
        try:
            url = "https://example.onrender.com/voice"
            params = {"From": "+12065550142", "To": "+12065550199", "CallSid": "CA123"}
            payload = url + "".join(f"{k}{params[k]}" for k in sorted(params))
            sig = base64.b64encode(hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()).decode()

            # Behind Render's TLS proxy the app sees http, but Twilio signed the https URL.
            r = await self.client.post("/voice", data=params, headers={
                "X-Forwarded-Proto": "https", "X-Forwarded-Host": "example.onrender.com",
                "X-Twilio-Signature": sig})
            self.assertEqual(r.status, 200)

            # Without the proxy headers the same signature does not match the internal URL.
            r2 = await self.client.post("/voice", data=params, headers={"X-Twilio-Signature": sig})
            self.assertEqual(r2.status, 403)
        finally:
            os.environ.pop("VALIDATE_TWILIO_SIGNATURE", None)
            os.environ.pop("TWILIO_AUTH_TOKEN", None)

    async def test_full_booking_call_over_websocket(self):
        ws = await self.client.ws_connect("/ws")
        await ws.send_json({
            "type": "setup", "sessionId": "VX0001", "accountSid": "AC0001",
            "callSid": "CA-e2e-0001", "from": "+12065550142", "to": "+12065550199",
            "callType": "PSTN", "direction": "inbound", "callStatus": "RINGING",
            "customParameters": {},
        })

        script = [
            "my kitchen sink is leaking",
            "it's urgent, water is everywhere",
            "tomorrow morning",
            "the first one",
            "my name is Jane Doe",
            "yes",
            "123 Main Street, Seattle",
            "yes, that's correct",
        ]
        replies = []
        end_seen = False
        for i, utterance in enumerate(script):
            await ws.send_json({"type": "prompt", "voicePrompt": utterance, "last": True, "lang": "en-US"})
            msg = await asyncio.wait_for(ws.receive_json(), timeout=5)
            self.assertEqual(msg["type"], "text")
            self.assertTrue(msg["last"])
            replies.append(msg["token"])
            if i == len(script) - 1:
                end_msg = await asyncio.wait_for(ws.receive_json(), timeout=5)
                self.assertEqual(end_msg["type"], "end")
                handoff = json.loads(end_msg["handoffData"])
                self.assertEqual(handoff["reasonCode"], "booked")
                self.assertTrue(handoff["bookingId"].startswith("BK-"))
                end_seen = True

        self.assertTrue(end_seen)
        # offered slots: three options on open days only (never a Sunday), first one is the morning window
        self.assertIn("Which one works best", replies[2])
        self.assertNotIn("Sunday", replies[2])
        self.assertIn("8 to 11 AM", replies[2])
        self.assertIn(replies[2].split("I can do ")[1].split(", 8 to 11")[0], replies[3])
        self.assertIn("Jane Doe", replies[6])
        self.assertIn("You're all set, Jane Doe", replies[7])

        await ws.close()
        await asyncio.sleep(0.2)

        bookings = _read_jsonl(self.data_dir / "bookings.jsonl")
        self.assertEqual(len(bookings), 1)
        b = bookings[0]
        self.assertEqual(b["name"], "Jane Doe")
        self.assertEqual(b["phone"], "2065550142")
        self.assertEqual(b["address"], "123 Main Street, Seattle")
        self.assertEqual(b["service_key"], "leak")
        self.assertTrue(b["urgent"])
        self.assertEqual(len(b["transcript"]), 16)  # 8 caller + 8 agent turns

        calls = _read_jsonl(self.data_dir / "calls.jsonl")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["outcome"], "booked")
        self.assertEqual(calls[0]["turns"], 8)
        self.assertEqual(calls[0]["booking_id"], b["id"])

        outbox = _read_jsonl(self.data_dir / "outbox.jsonl")
        self.assertEqual(len(outbox), 1)
        self.assertIn("Jane Doe", outbox[0]["body"])
        self.assertIn("leak repair", outbox[0]["body"])

        summary = await (await self.client.get("/api/summary")).json()
        self.assertEqual(summary["calls_answered"], 1)
        self.assertEqual(summary["bookings"], 1)
        self.assertEqual(summary["booking_rate"], 1.0)

        dash = await self.client.get("/")
        self.assertEqual(dash.status, 200)
        self.assertIn("Owner Dashboard", await dash.text())

    async def test_dtmf_confirm_and_incomplete_call_logging(self):
        ws = await self.client.ws_connect("/ws")
        await ws.send_json({"type": "setup", "callSid": "CA-e2e-0002", "from": "+12065550100"})
        for u in ["my toilet won't flush", "not urgent", "tomorrow afternoon", "first", "Ann Smith"]:
            await ws.send_json({"type": "prompt", "voicePrompt": u, "last": True})
            await asyncio.wait_for(ws.receive_json(), timeout=5)
        # caller-id confirm via DTMF "1" = yes
        await ws.send_json({"type": "dtmf", "digit": "1"})
        msg = await asyncio.wait_for(ws.receive_json(), timeout=5)
        self.assertIn("service address", msg["token"].lower())
        # hang up mid-call
        await ws.close()
        await asyncio.sleep(0.2)
        calls = _read_jsonl(self.data_dir / "calls.jsonl")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["outcome"], "incomplete")
        self.assertEqual(calls[0]["service"], "toilet")

    async def test_partial_prompt_is_ignored(self):
        ws = await self.client.ws_connect("/ws")
        await ws.send_json({"type": "setup", "callSid": "CA-e2e-0003", "from": "+12065550111"})
        await ws.send_json({"type": "prompt", "voicePrompt": "my sink", "last": False})
        await ws.send_json({"type": "prompt", "voicePrompt": "my sink is leaking", "last": True})
        msg = await asyncio.wait_for(ws.receive_json(), timeout=5)
        self.assertIn("urgent", msg["token"].lower())
        await ws.close()

    async def test_healthz(self):
        r = await self.client.get("/healthz")
        self.assertEqual(r.status, 200)
        self.assertEqual((await r.json())["ok"], True)


if __name__ == "__main__":
    unittest.main()
