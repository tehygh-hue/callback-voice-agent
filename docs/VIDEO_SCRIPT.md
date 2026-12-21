# Demo video — 2:30 script (limit: 3:00)

Recording setup: screen record of the dashboard + real phone call (speakerphone) + titles. No third-party
music. Everything on screen must be what actually happens — no staged edits of the booking record.

| Time | Shot | Narration (text on screen / TTS voiceover if no narrator) |
| --- | --- | --- |
| 0:00–0:15 | Title card over a ringing desk phone: **"Missed calls are lost jobs."** Then cut to a plumber's hands under a sink. | "A plumber under a sink can't answer the phone. An unanswered call is usually a customer calling the next name on Google." |
| 0:15–0:30 | Show the Twilio number and the TwiML webhook line: `POST /voice → <ConversationRelay>`. Title: **"Callback — after-hours voice booking agent".** | "This is Callback. It answers the business's Twilio number with ConversationRelay, and books the job." |
| 0:30–1:25 | **Live call, speakerphone.** Dial the number. On-screen captions of each turn. Show the actual dialogue: leak → urgent → "tomorrow morning" → "the first one" → name → caller-ID → address → confirm → "yes". | Capture the real agent voice. Overlay captions: "identifies job → urgency → real open slots → confirms → books". |
| 1:25–1:40 | Owner's phone receives the SMS: "Jane Doe, your leak repair appointment is booked for Monday, Dec 21, 8 to 11 AM. Booking BK-…". | "The customer gets a text. The owner gets the booking." |
| 1:40–2:00 | Dashboard (`/`): calls answered 1, bookings 1, booking rate 100%, the booking row and the transcript. Refresh shows it live. | "The dashboard shows every call answered, every job booked, and the full transcript." |
| 2:00–2:20 | Second short call demonstration: ask **"how much is it?"** mid-flow (it answers and re-asks), then **"I smell gas"** (it gives the safety instruction first). | "It answers real questions without losing the caller's place — and if there's a gas smell, safety comes first." |
| 2:20–2:30 | End card: repo URL, tests line (`20/20 passing`), stack line `Twilio ConversationRelay · aiohttp · Python`. | "Callback — the phone agent that books the job while your hands are busy." |

## Rules bookkeeping

- Length: 2:30 (< 3:00 as required).
- Footage shows the project functioning on the device it was built for (a live phone call + browser dashboard).
- No third-party trademarks or copyrighted music.
- Uploaded publicly to YouTube; link pasted into the Devpost form.

## Pre-recording checklist

- [ ] Twilio number live, webhook set to `https://<host>/voice`
- [ ] Demo data cleared (`rm -f data/*.jsonl`) so the dashboard starts at 0
- [ ] Twilio SMS configured (`TWILIO_SMS_FROM`) or mention the outbox on-screen instead
- [ ] Second phone or VoIP to make the call (speakerphone for clean audio capture)
- [ ] Rehearse the exact caller lines from `docs/demo_transcript.md`
