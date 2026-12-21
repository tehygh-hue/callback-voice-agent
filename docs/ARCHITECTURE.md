# Architecture

## Components

| Component | File | Responsibility |
| --- | --- | --- |
| HTTP + WS server | `app.py` | TwiML webhook `POST /voice`, ConversationRelay WebSocket `GET /ws`, `POST /call-complete`, dashboard + `GET /api/summary`, `GET /healthz` |
| NLU helpers | `agent/nlu.py` | service detection, emergency/gas detection, date-time parsing, phone/name parsing, slot choice, slot generation |
| Dialog state machine | `agent/dialog.py` | one deterministic function per state; produces spoken text + optional booking |
| Store | `agent/store.py` | JSONL persistence (`bookings.jsonl`, `calls.jsonl`) + metrics |
| SMS | `agent/notify.py` | Twilio REST `Messages.json` when credentials exist, else `outbox.jsonl` |
| Dashboard | `static/dashboard.html` | owner view: calls answered, bookings, booking rate, transcripts |

## Call sequence

```mermaid
sequenceDiagram
    participant C as Caller
    participant T as Twilio Number / ConversationRelay
    participant S as Callback server
    participant D as JSONL store
    participant O as Owner dashboard

    C->>T: dials the number
    T->>S: POST /voice (From, To, CallSid)
    S-->>T: TwiML <Connect><ConversationRelay url="wss://.../ws" welcomeGreeting="..."/>
    T->>S: WSS connect
    T->>S: {type:"setup", callSid, from}
    T->>C: speaks welcomeGreeting
    loop each caller turn
        C->>T: speech
        T->>S: {type:"prompt", voicePrompt, last:true}
        S->>S: BookingDialog.handle(text) -> Turn
        S-->>T: {type:"text", token, last:true}
        T->>C: TTS
    end
    Note over S: on "yes" at confirm: booking persisted + SMS sent
    S-->>T: {type:"end", handoffData:{"reasonCode":"booked","bookingId":"BK-..."}}
    T->>S: POST /call-complete
    S->>D: calls.jsonl (outcome, turns, transcript, booking_id)
    O->>S: GET /api/summary every 15s
```

## Dialog state machine

```mermaid
stateDiagram-v2
    [*] --> ask_service
    ask_service --> safety_gas : gas smell detected
    ask_service --> ask_urgency : service found, urgency unknown
    ask_service --> ask_time : service + urgency + time in one breath
    ask_service --> ask_service : not understood (focused retry)
    safety_gas --> ask_time
    ask_urgency --> ask_time
    ask_time --> offer_slots : time preference parsed
    offer_slots --> offer_slots : restated time / unclear pick
    offer_slots --> ask_name : option chosen
    ask_name --> confirm_caller_id : caller-ID present
    ask_name --> ask_phone : no caller-ID
    confirm_caller_id --> ask_address : yes
    confirm_caller_id --> ask_phone : no
    ask_phone --> ask_address : 10 digits parsed
    ask_address --> confirm
    confirm --> done : yes → booking created
    confirm --> change_menu : no
    change_menu --> ask_time
    change_menu --> ask_name
    change_menu --> ask_phone
    change_menu --> ask_address
    change_menu --> ask_service
    done --> [*]
```

Any state can answer FAQ intents (price, hours, service area, warranty, payment) and then re-asks the
pending question — the caller never loses their place. "cancel / never mind / bye" ends the call without a
booking and logs the call as `abandoned`.

## Slot model

* Working days: Monday–Saturday. Sunday callers are moved to the next Monday (spoke: "Sundays are for
  emergency calls only").
* Windows: 8–11, 11–14, 14–17, 17–19.
* A slot already present in `bookings.jsonl` is never offered again (`taken_slot_keys()`).
* Same-day slots need ~1h lead time (`now_hour` check).
* If the requested window is full, the agent offers the next window on the same day first, then the next
  open days (up to 30 days out).

## Design decisions

| Decision | Why |
| --- | --- |
| Deterministic slot-filling instead of LLM-first | Live phone calls punish latency and hallucination. Pricing, availability and safety wording must be exact and are all testable this way. Cost per call stays $0. |
| aiohttp single process | One process serves HTTP + WebSocket + dashboard, zero extra infrastructure, fits free tiers (Render web service, Fly, a VM). |
| ConversationRelay (not Media Streams) | Twilio handles STT+TTS and barge-in (`interruptible="any"`); we only exchange JSON text turns — far less code to break. |
| JSONL store | Zero setup for the demo; trivially inspectable by judges; swap `agent/store.py` for Postgres for production. |
| Caller-ID confirmation before asking for a number | Saves a turn for ~all mobile callers and reduces transcription errors. |
| Gas/emergency safety branch | A booking agent must never bury a safety instruction under a booking flow. |
| Signature validation is available (`VALIDATE_TWILIO_SIGNATURE=true`) | Webhook hardening; enabled in production deploys. Note: Twilio does not sign WebSocket frames the same way — we only rely on WSS. |
| Partial prompts ignored (`last:false`) | ConversationRelay may stream interim transcripts; acting on them causes double answers. |

## Failure handling

* Twilio sends `{type:"error", description}` → logged on the call record (`errors[]`), the call keeps going.
* WebSocket closes early → `finally` block writes the call record with `outcome: incomplete|abandoned`.
* SMS failure (bad credentials, API error) → recorded in `errors[]`, booking is still saved.
* Malformed JSON from the socket → skipped and recorded, never crashes the handler.
* The `end` message passes `handoffData` (`reasonCode`, `bookingId`) to Twilio's `<Connect action>` callback
  (`POST /call-complete`), so a downstream CRM can pick it up.

## Measured in the demo run

| Metric | Value |
| --- | --- |
| Tests | 20/20 passing (`python -m unittest discover -s tests`) |
| Simulated call | 8 caller turns → booking `BK-…` created, SMS queued |
| Turn latency | < 5 ms per turn in-process (no model round-trip) |
| External services required at runtime | Twilio only (for PSTN/STT/TTS/SMS) |
