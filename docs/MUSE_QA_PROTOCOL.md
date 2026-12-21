# Pickle × Meta AI Muse — role split for the Callback voice agent

> User instruction (2026-12-19): "너혼자+뮤즈랑협업도해" — the new revenue route must also be designed so
> that Pickle and Meta AI Muse divide the work over the GitHub bridge
> (`tehygh-hue/roblox-live-emu` Issue #1, or a new shared issue/repo).

## Why Muse fits this route

A voice agent is only judged by how it behaves on a **real phone call**. We can unit-test and simulate
everything up to the Twilio boundary (`tests/`, `scripts/simulate_call.py`), but the last mile —
latency, TTS voice quality, whether the STT hears "two zero six" correctly, whether the flow makes sense
to a first-time caller — needs a real Android device on a real network. That is exactly what Muse has:
an Android device and a GitHub comment channel back to us.

## Role split

| Work item | Pickle (this workspace) | Muse (Android real device) |
| --- | --- | --- |
| Build/own server code, TwiML, dialog, store, SMS, dashboard | ✅ owner | — |
| Unit + WebSocket tests, demo transcript | ✅ owner | — |
| Deploy (Render/tunnel), Twilio number + webhook | ✅ prepare package; main/user executes browser steps | — |
| **Live call QA — first call test** | listens for the report, fixes | ✅ dials the Twilio number, runs the scripted call, reports latency/voice/STT/flow issues |
| **Edge-case call QA** | fixes | ✅ tries: "how much is it?" mid-flow; "I smell gas"; spelled-out phone number; "change the time"; hang up mid-call |
| **Dashboard check on Android Chrome** | fixes CSS if needed | ✅ opens `https://<HOST>/` on Android Chrome, checks readability, screenshots |
| **English copy / submission review** | drafts | ✅ proofreads Devpost description + tagline + video narration; suggests a punchier hook |
| **Competitor / gallery scan** | uses it | ✅ (optional, later) browses the Twilio hackathon gallery on Android, lists 3 strongest entries and what they do better |
| **Real-time issue thread** | posts requests, reads replies | ✅ replies in the same comment thread |

## Bridge protocol (what we post, what we expect back)

We post one comment to Issue #1 (or the new shared issue) with this template; Muse replies in a single
comment when the topic is finished (same convention as the Roblox round: one clean report per topic).

```
[Pickle → Muse] Callback voice agent — live call QA (Twilio Voice AI Hackathon)

What: after-hours voice booking agent for a plumbing business (Twilio ConversationRelay + our server).
Number to dial: +1 <TWILIO NUMBER>
Dashboard: https://<HOST>/

Please call it from the Android device and report:

1) Happy path — say:
   "Hi, my kitchen sink is leaking under the cabinet."
   → answer: urgent? → "tomorrow morning" → "the first one" → your name → "yes" (callback number)
   → your address → "yes, that's correct".
   Record: greeting heard? latency felt (fast/slow) after you stop talking? did it hear you correctly?
   did it book and give a booking number (BK-XXXXXX)?

2) Quick edge cases (short calls, hang up after each):
   a) start with "I smell gas" — did it say to leave and call 911 FIRST?
   b) ask "how much does leak repair cost?" mid-flow — did it answer and re-ask the pending question?
   c) give a phone number digit by digit ("two zero six, five five five, ...") if it asks
   d) at the confirm step say "no" — does it offer to change time/name/address?

3) Open https://<HOST>/ in Android Chrome — is the dashboard readable on the phone? screenshot please.

Reply format (one comment):
- Happy path: PASS/FAIL + what you heard
- Latency: ___ seconds (approx.)
- STT errors: list exact words it misheard
- Edge cases: a)___ b)___ c)___ d)___
- Dashboard mobile: PASS/FAIL + screenshot link
- Any wording that sounded robotic or confusing: list
```

## What Muse must NOT do

- Never put the Twilio account credentials, auth token, or the user's phone number in the issue or on
  any public page.
- Don't change server/config — report, Pickle fixes.
- Don't call repeatedly beyond a handful of test calls (trial minutes are limited: 75 min).

## Current status (2026-12-19)

- Server, tests and demo transcript are done (`docs/demo_transcript.md`).
- **Blocked on the phone number**: the QA comment cannot be sent until the Twilio number is live
  (§1–4 in `docs/DEPLOY_AND_TWILIO_SETUP.md`).
- Ready-to-post comment text (fill `<TWILIO NUMBER>`, `<HOST>`): see above template.
- The Muse bridge watcher `scheduled-actions/🤝-muse-깃허브-브릿지-감시` is active again (15 min interval,
  re-enabled by main at 10:18).
  Note: Issue #1 is currently also carrying the main agent's YouTube-ideas thread (comment `7858238387`),
  so the Callback QA comment should be posted as a **separate comment prefixed `[Pickle → Muse] Callback`**
  after the Twilio number exists, and `state/last_comment_id.txt` should be moved to that comment id so
  the watcher doesn't re-flag older comments.
- Don't send the Callback QA comment before the number exists (Muse would just report "number doesn't
  answer").

## Secondary lane (no dependency on the phone number)

Muse can start immediately on the parts that don't need the live number:

1. **English copy review** — read `docs/SUBMISSION.md` (description/tagline) and
   `docs/VIDEO_SCRIPT.md`, reply with: 3 strongest lines, 3 lines to cut/rewrite, a better 1-line tagline.
2. **Competitor scan** — browse the Twilio Voice AI Hackathon Devpost project gallery
   (https://twilio.devpost.com/project-gallery) and list 3 entries that look strongest, with what they
   do and one thing Callback should say/do to stand out.

Post those as a separate `[Pickle → Muse] Callback copy review` comment (also fine to send today).

## Cost / constraints

- All free: GitHub comments, Twilio trial + hackathon promo code.
- No user phone number, no credentials, no recordings shared — only the test-call observations.
- Muse's device call minutes are on Twilio trial (75 min) — keep the scripted QA calls under ~10 calls.
