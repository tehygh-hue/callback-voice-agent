# Privacy & data notes

## What the server receives and stores

| Data | Stored where | Why |
| --- | --- | --- |
| Caller phone number (`from` from Twilio setup message) | `calls.jsonl`, `bookings.jsonl` | Callback / SMS |
| Caller name, service address | `bookings.jsonl` | Booking |
| Transcript of the call, turn by turn (text only) | `bookings.jsonl` and `calls.jsonl` | Owner dashboard, QA |
| Call metadata: callSid, duration, turns, outcome | `calls.jsonl` | Dashboard metrics |
| SMS body and destination | `outbox.jsonl` | Audit / demo without Twilio credentials |

## What the server does NOT receive or store

- **No audio or video recordings.** Twilio ConversationRelay sends speech-to-text results as JSON text
  (`voicePrompt`); the audio stream never reaches this server.
- No payment data, no account credentials.
- No analytics or third-party tracking in the dashboard.

## Where data goes

- Twilio (ConversationRelay STT/TTS; SMS REST API) — Twilio's own privacy terms apply.
- The demo host's local disk (JSONL files). Nothing is sent anywhere else.

## Retention and deletion

- The demo data lives under `DATA_DIR` and can be cleared with `rm -f data/*.jsonl`.
- For a production deployment: add a retention window (e.g., delete `calls.jsonl` transcripts after 30
  days) and a customer deletion request path — documented as next step, not yet automated.

## Demo/deployment guidance

- Do not put real customer data in the public repository; `.gitignore` excludes `data/`, `demo_data/`.
- Twilio credentials are only read from environment variables (`TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`)
  and are never logged.
- Enable `VALIDATE_TWILIO_SIGNATURE=true` in production so `POST /voice` only accepts calls signed by
  Twilio.
