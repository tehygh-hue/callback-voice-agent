# Devpost submission — copy-paste draft

**Hackathon**: Twilio Voice AI Hackathon — *Build AI agents people actually want to talk to*
**Track**: Track 1 — The Voice AI Agent
**Submission deadline**: 2027-01-25 17:00 PT (2027-01-26 10:00 KST)
**Rules check (2026-12-19)**: adults of legal age; Korea not in the excluded list; free Twilio trial; promo code $25
on request (until Jan 22); ConversationRelay requires an upgraded account (promo code covers it); video
< 3 min on YouTube; public open-source repo; provide the phone number to dial.

---

## Project name

**Callback — the phone agent that books the job while your hands are busy**

## Tagline (≤ 120 chars)

An after-hours voice agent that answers a trade business's missed calls, quotes, and books the job.

## Which track?

Track 1 — The Voice AI Agent

## "Built with" tags

`twilio`, `twilio-conversationrelay`, `python`, `aiohttp`, `websockets`, `voice-ai`, `sms`

## Description (Devpost "About the project")

### Inspiration

A plumber under a sink, a roofer on a ladder, a salon owner mid-cut — they cannot answer the phone, and
an unanswered call is usually a customer calling the next name on Google. Missed-call text-back is a
to-do; it does not quote, qualify, or put anything on the calendar. We wanted a voice agent that picks up,
sounds like the business, and ends the call with a real appointment in the book.

### What it does

Callback answers the business's Twilio number with Twilio **ConversationRelay** and runs a short, natural
booking call:

- Greets the caller and identifies the job (leak, drain, water heater, toilet, faucet, heating).
- Checks urgency, and for gas smell gives the safety instruction first ("leave the building, call 911,
  then your gas utility") before anything else.
- Answers real questions any time — price range, opening hours, service area, warranty, payment — and
  re-asks the pending question so the caller never loses their place.
- Offers up to three genuinely open windows (Mon–Sat, 8 AM–7 PM; Sundays skipped; already-booked slots
  excluded; same-day lead time respected).
- Confirms the caller-ID as the callback number (or takes it digit by digit), collects name and address,
  reads the full summary back with an honest price range and "no call-out fee", and books on "yes".
- Saves the booking, sends an SMS confirmation via Twilio, and updates the owner's live dashboard
  (calls answered, jobs booked, booking rate, transcripts).
- Handles barge-in (`interruptible="any"`), DTMF ("press 1 to confirm"), and mid-call changes ("no, change
  the time").

### How we built it

- **Voice layer**: Twilio `<Connect><ConversationRelay>` TwiML from `POST /voice`; the server exchanges
  JSON `setup` / `prompt` / `dtmf` / `interrupt` → `text` / `end` messages over WSS. TTS and STT are
  handled by Twilio (ElevenLabs voice, Deepgram transcription); hints bias the recognizer toward the
  service vocabulary.
- **Dialog layer**: a deterministic, fully unit-tested state machine (`agent/dialog.py`) with its own
  NLU (`agent/nlu.py`) for service classification, date/time expressions ("tomorrow morning",
  "Thursday at 2pm", "asap"), ordinal slot picks ("the first one"), spelled-out phone numbers, and
  yes/no/change detection.
- **Data layer**: bookings, calls and the SMS outbox are newline-delimited JSON; the dashboard is a single
  static page polling `/api/summary`.
- **Ops**: one `aiohttp` process serves HTTP + WebSocket; Twilio request-signature validation is one
  env flag; SMS goes through Twilio's REST API (falls back to an outbox file in local demo mode).

### Challenges we ran into

- **Latency on a phone call is brutal.** Every model round-trip is dead air. We moved pricing,
  availability and confirmations into code so a turn is answered in milliseconds and can never invent a
  slot or a price.
- **Speech-to-text is not clean text.** "Two zero six, five five five, one two three four" has to become
  a phone number; "first one" has to mean the first offered slot. Both are handled and covered by tests.
- **Being interrupted.** Callers talk over the agent. With `interruptible="any"` the agent stops speaking
  when the caller barges in; the state machine still only advances on end-of-turn (`last: true`) prompts.
- **Not trapping the caller.** A FAQ answer or a wrong pick never resets the funnel — the agent answers,
  then re-asks the pending question.

### Accomplishments we're proud of

- A complete, working booking call: **20 automated tests** (dialog/NLU + end-to-end WebSocket call) pass,
  and the simulated call in `docs/demo_transcript.md` creates a real booking and SMS.
- Zero marginal AI cost per call and sub-5 ms turn latency: the only external dependency is Twilio.
- Safety-first handling (gas/emergency) and honest quoting ("$150 to $350, no call-out fee, exact quote
  on site").
- A dashboard the owner actually needs — answered calls, booked jobs, booking rate, transcripts.

### What we learned

Scripted voice flows get a bad rap because they are usually rigid. With careful turn design — confirm
caller-ID, accept ordinals, answer FAQ without losing state, never dead-end — a deterministic agent feels
responsive and trustworthy on the phone, and it is testable the way you want a money-handling flow to be
tested.

### What's next

- Hybrid LLM mode for free-form chit-chat and unusual jobs (the state machine keeps ownership of slots,
  prices and confirmations).
- Real calendar sync (Google Calendar / Jobber / ServiceTitan) and an owner SMS digest.
- Multi-location businesses and Spanish (ConversationRelay language switch mid-call).
- Missed-call trigger: when the owner declines a call, Twilio forwards it to Callback instead.

---

## Testing instructions (Devpost "Try it out" — keep under 255 characters if possible)

> Dial **<TWILIO NUMBER>** and say "my kitchen sink is leaking under the cabinet". Answer the agent's
> questions (e.g. "tomorrow morning", "the first one", your name and address) and confirm with "yes".
> The owner dashboard is at https://<HOST>/ and shows the booking and transcript. Try "how much is it?",
> "are you open Sunday?", or "I smell gas" at any point.

(If the number must be filled after Twilio setup: the exact one-line version is
`Dial <NUMBER>: say "my kitchen sink is leaking", pick "tomorrow morning", "the first one", give name and
address, say "yes". Dashboard: https://<HOST>/ . Try "how much?" and "I smell gas" too.`)

## Repository

https://github.com/tehygh-hue/callback-voice-agent (public, MIT) — to be created/pushed after account step.

## Video

<YOUTUBE LINK> — script in `docs/VIDEO_SCRIPT.md` (2:30, < 3 min limit).

## Submission checklist (checked against the official rules on 2026-12-19)

| Rule | Status |
| --- | --- |
| Working project in Track 1 using ConversationRelay | Code complete; demo-ready |
| Public open-source repository with license | README + MIT LICENSE ready; repo push pending (GitHub account) |
| Phone number to dial (or outbound-call trigger) | Pending Twilio account + number |
| Demo video < 3 min on YouTube | Script ready; recording pending live number |
| Text description | This document |
| All materials in English | Yes |
| Project created during the submission period (2026-12-01 → 2027-01-25) | Yes (built 2026-12-19 KST) |
| Entry free (no purchase) | Twilio free trial + hackathon promo code = $0 |
