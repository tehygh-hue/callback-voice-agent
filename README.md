# Callback — your phone answers, quotes, and books the job while your hands are busy

> Twilio Voice AI Hackathon 2026 · **Track 1 — The Voice AI Agent** · Team: 이용균 (solo)

A trade business misses calls all day because the owner is under a sink or on a roof. Those missed
calls are lost revenue. **Callback** is an after-hours voice agent that answers on the business's
Twilio number, talks the caller through the problem, offers real open appointment windows, books
one, saves the job for the owner's dashboard, and texts the customer a confirmation.

```
Caller ──PSTN──▶ Twilio number ──<ConversationRelay>──WSS──▶ Callback server (this repo)
                     ▲                                            │
                     │ TTS/STT via Twilio ConversationRelay       ├─ booking dialog (deterministic state machine)
                     ▼                                            ├─ JSONL store (bookings, calls)
              Voice conversation                                  ├─ SMS confirmation (Twilio REST)
                                                                   └─ Owner dashboard  GET /
```

## What it does (live call in ~90 seconds)

1. Caller dials the number → Twilio **ConversationRelay** connects to this server over WebSocket.
2. Agent greets, identifies the job ("leaking sink", "clogged drain", "no hot water", …), checks urgency,
   and handles gas/emergency safety first ("leave the building and call 911").
3. Offers up to 3 real open slots that respect business hours (Mon–Sat, 8 AM–7 PM; Sundays skipped) and
   already-booked slots.
4. Confirms caller-ID as callback number (or takes it digit-by-digit), collects name + service address,
   reads back the full summary with an honest price range, and books on "yes".
5. Booking is saved (`data/bookings.jsonl`), the customer gets an SMS, and the owner's dashboard updates.
6. Questions any time — "how much is it?", "are you open Sunday?", "what's the warranty?" — are answered
   without losing the caller's place in the flow.

## Evidence in this repo (all runnable offline)

| File | What it is |
| --- | --- |
| `docs/demo_transcript.md` | Full 18-line simulated ConversationRelay call, start → booked, with the created booking JSON |
| `docs/sample_twiml.xml` | The exact TwiML returned by `POST /voice` |
| `docs/sample_booking.json` | The booking record produced by the demo call |
| `docs/ARCHITECTURE.md` | Components, state machine, design decisions, failure handling |
| `docs/SUBMISSION.md` | Devpost submission text (description, testing instructions, built-with) |
| `docs/VIDEO_SCRIPT.md` | 2:30 demo video shot list + narration |
| `docs/DEPLOY_AND_TWILIO_SETUP.md` | 0-cost deploy + Twilio console steps + submission checklist |
| `docs/MUSE_QA_PROTOCOL.md` | Role split with Meta AI Muse (Android real-device QA + copy review via GitHub issue) |
| `docs/PRIVACY.md` | What data is stored and what is not |

## Run locally

Requires Python 3.12 and one dependency (`aiohttp`).

```bash
pip install -r requirements.txt
python app.py                    # http://localhost:8080  (dashboard + /voice + /ws)
python -m unittest discover -s tests   # 20 tests: 15 dialog/NLU + 5 end-to-end WebSocket
python scripts/simulate_call.py       # replays a full call, rewrites docs/demo_transcript.md
```

Then expose the port over HTTPS and point your Twilio number's Voice webhook at `https://<host>/voice`.
Full walkthrough: [`docs/DEPLOY_AND_TWILIO_SETUP.md`](docs/DEPLOY_AND_TWILIO_SETUP.md).

## Configuration (environment variables)

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8080` | HTTP port |
| `DATA_DIR` | `./data` | Where `bookings.jsonl`, `calls.jsonl`, `outbox.jsonl` live |
| `PUBLIC_WSS_URL` | derived from request host | Override the `wss://…/ws` URL written into TwiML (use behind proxies) |
| `BUSINESS_NAME` | `Harbor Plumbing & Heating` | Demo business name in greeting / SMS |
| `BUSINESS_HOURS` | `Monday through Saturday, 8 AM to 7 PM` | Hours spoken by the agent |
| `BUSINESS_AREA` | `the greater metro area, about 30 miles around downtown` | Service area answer |
| `TTS_PROVIDER` / `TTS_VOICE` | `ElevenLabs` / `UgBBYS2sOqTuMpoF3BR0` | ConversationRelay voice |
| `STT_PROVIDER` / `STT_MODEL` | `Deepgram` / `nova-3-general` | ConversationRelay transcription |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | unset | Enables real SMS via Twilio REST |
| `TWILIO_SMS_FROM` (or `TWILIO_PHONE_NUMBER`) | unset | SMS sender (E.164) |
| `VALIDATE_TWILIO_SIGNATURE` | `false` | Set `true` to verify `X-Twilio-Signature` on `POST /voice` |

Without Twilio credentials the server still runs end to end: bookings and calls persist to JSONL, and
the SMS is written to `data/outbox.jsonl` instead of sent.

## Why a deterministic dialog instead of an LLM prompt?

* **Latency**: every turn is computed in microseconds; no model round-trip before TTS starts.
* **Cost**: $0 marginal cost per call — the only spend is Twilio usage (this hackathon's free trial / promo credit).
* **Predictability on a live call**: no hallucinated prices or slots; every number the agent says comes
  from the service table and the booking store.
* **Testability**: the whole conversation is covered by unit + WebSocket tests; the exact same code path
  runs in production.

The `BookingDialog.handle(text) -> Turn` method is the only seam an LLM would need to touch. A hybrid
(LLM for free-form chit-chat, state machine for slots/prices/confirmation) is the documented next step,
not a rewrite.

## Project layout

```
app.py                  aiohttp server: /voice (TwiML), /ws (ConversationRelay), /api/summary, / dashboard
agent/nlu.py            service detection, date/time parsing, phone/name parsing, slot generation
agent/dialog.py         booking state machine (ask_service → ask_urgency → … → confirm → booked)
agent/store.py          JSONL booking/call store + metrics
agent/notify.py         Twilio SMS confirmation (or outbox file without credentials)
static/dashboard.html   owner dashboard (calls answered, bookings, booking rate, transcripts)
tests/                  20 tests (unittest)
scripts/simulate_call.py deterministic demo call → docs/demo_transcript.md
```

## License

MIT — see [LICENSE](LICENSE).

---

### 한국어 요약

- **무엇**: 전화를 못 받는 수리·설비 업체 사장님 대신 전화를 받아 증상 접수 → 방문 시간 안내 → 예약 확정 →
  문자 발송 → 사장님 대시보드 기록까지 끝내는 음성 예약 에이전트.
- **구성**: Twilio ConversationRelay(음성 인식·합성) + 이 저장소의 aiohttp 서버(대화 상태머신·예약 저장·문자·대시보드).
- **비용**: Twilio 무료 트라이얼(카드 불필요) + 해커톤 프로모 코드 $25, 서버는 무료 티어 → 0원.
- **검증**: 단위·웹소켓 20개 테스트 통과, 시뮬레이션 통화 1건으로 예약 생성·문자 아웃박스·대시보드 지표 확인 완료.
