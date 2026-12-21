# Deploy + Twilio setup + submission checklist (0원)

Everything below is free: Twilio trial (no credit card), the hackathon's $25 promo code, and a free web
service host. Time: ~30–45 minutes once accounts exist.

## 0. What is already done (in this repo)

- [x] Working server: `app.py` (HTTP + WebSocket), dialog, store, SMS, dashboard
- [x] 20/20 tests passing; simulated call produces booking + SMS outbox (`docs/demo_transcript.md`)
- [x] Devpost copy (`docs/SUBMISSION.md`), video script (`docs/VIDEO_SCRIPT.md`), privacy note

## 1. Twilio account + number (free, no card)

1. Go to https://www.twilio.com/try-twilio — sign up with the user's email; verify a phone number.
   (Trial: no card required, 75 voice minutes, expires 30 days after sign-up.)
2. Console → **Phone Numbers → Manage → Buy a number** → pick a **Voice-capable** number (trial includes
   a number at no charge). A US number in area code 206 (Seattle) matches the demo business.
3. Console → **Phone Numbers → Manage → Active numbers → (your number) → Configure**:
   - "A call comes in": **Webhook**, `https://<HOST>/voice`, HTTP **POST**.
4. (Optional, for real SMS) Make sure the number has SMS capability and set env `TWILIO_SMS_FROM` to it.

### 1b. Hackathon promo code — needed for ConversationRelay

Twilio Voice AI Hackathon rules (read 2026-12-19): trial accounts **cannot** use ConversationRelay
until the account is upgraded. Registered entrants can request one **$25 promo code** through the
hackathon's credit request form (linked in the rules, Google Form) — deadline **2027-01-22 12:00 PT**,
first-come while supplies last, allow 3 business days (holiday pause Dec 23 – Jan 4). Redeem on the
Twilio account: Billing → Add Funds → Promo Code (or when upgrading the trial). Promo expires
2027-01-25 17:00 PT.

> If the promo code cannot be obtained: an upgraded account with a top-up costs real money, which is not
> allowed without the user's yes. Fallback: keep the submission prepared and let the main agent decide.
> Do not add a card.

## 2. Deploy the server (free)

### Option A — Render (free web service; no card)

1. Push this folder to a public GitHub repo (see §4).
2. Render → New → Web Service → connect the repo.
   - Runtime: Python 3.12 · Build: `pip install -r requirements.txt` · Start: `python app.py`
   - Or use the included `render.yaml` (Blueprint).
3. Env vars: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_SMS_FROM`, `VALIDATE_TWILIO_SIGNATURE=true`,
   `PUBLIC_WSS_URL=wss://<your-service>.onrender.com/ws`.
4. Confirm `https://<your-service>.onrender.com/healthz` returns `{"ok": true}`.

### Option B — local + free tunnel

`python app.py` then `cloudflared tunnel --url http://localhost:8080` (free, no account), and put the
`https://…trycloudflare.com` host into the Twilio webhook and `PUBLIC_WSS_URL`. Good for the demo video;
Option A is better for judges who call later (the trial expires; a hosted server keeps running).

## 3. Verify on a real call

1. Call the Twilio number and run the script from `docs/demo_transcript.md`:
   "Hi, my kitchen sink is leaking under the cabinet."
2. Check `https://<HOST>/` → calls answered = 1, bookings = 1, the booking row and transcript show.
3. Try "how much is it?" mid-flow (answers and re-asks), and start a call with "I smell gas" (safety first).
4. Check `data/outbox.jsonl` (or the customer's SMS) for the confirmation text.

## 4. Public GitHub repository (Devpost requires it)

Repo name: `callback-voice-agent` · License: MIT (LICENSE is in this folder) · Description:
"After-hours voice booking agent for home-services businesses — Twilio ConversationRelay + Python."

Push steps (either the `gh` CLI if repo creation is permitted, or GitHub web UI):
```bash
git init && git add . && git commit -m "Callback: Twilio ConversationRelay voice booking agent"
gh repo create tehygh-hue/callback-voice-agent --public --source=. --push \
  --description "After-hours voice booking agent for home-services businesses (Twilio ConversationRelay)"
```
Note: the Pickle GitHub App has previously failed to create repositories (403). If so, create the repo
in the browser under the `tehygh-hue` session, then push. Before pushing: confirm `.gitignore` excludes
`data/`, `demo_data/`, `__pycache__/`, and that no secrets are in the repo.

## 5. Devpost submission (deadline 2027-01-25 17:00 PT = 2027-01-26 10:00 KST)

1. https://twilio.devpost.com/ → **Join Hackathon** (Devpost account `tehygh@gmail.com` already exists from
   Codegeist 2026).
2. Fill the submission form with the text in `docs/SUBMISSION.md`:
   - Project name · tagline · Track 1
   - Built with tags
   - Description (About the project)
   - "Try it out" instructions + phone number
   - GitHub repo URL · YouTube video URL
3. Upload the demo video to YouTube (public) — script in `docs/VIDEO_SCRIPT.md` (2:30).
4. Submit before the deadline. Judging Feb 4–16; winners Feb 19, 2027.

## 6. Blockers the main agent must clear (in order)

| # | Step | Why it needs the main agent / user | Time | Free? |
| --- | --- | --- | --- | --- |
| 1 | Twilio signup + phone verify (user's phone receives one code) | browser + phone code | 10 min | Yes |
| 2 | Twilio number (Voice) | browser console | 3 min | Yes (trial) |
| 3 | Hackathon promo code request form (must be registered on Devpost first) | Google form, registered entrant | 5 min | Yes |
| 4 | Redeem promo ($25) → upgrade trial so ConversationRelay is available | browser billing | 5 min | Yes (promo) |
| 5 | Render web service deploy (+ env vars) | browser/GitHub connect | 10 min | Yes |
| 6 | Public GitHub repo push | GitHub repo create (403 risk) | 5 min | Yes |
| 7 | Real call test (calls the number) | any phone / Muse Android | 5 min | — |
| 8 | Record 2:30 video + upload to YouTube | screen recording | 30 min | Yes |
| 9 | Devpost submit | browser | 10 min | Yes |

Fallbacks if a blocker cannot be cleared:

- **No Twilio promo/upgrade** → the project still runs locally and the repo + description stand;
  the submission would have no live number (weakens judging) — ask the user before any paid top-up.
- **No Render** → local server + cloudflared tunnel is enough for the demo video; judges call the number
  only during the judging window, so a stable host is strongly preferred.
- **No time for the full form** → the Devpost draft text in `docs/SUBMISSION.md` is complete; only the
  number/host/video link placeholders need filling.
