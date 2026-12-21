"""Lightweight, dependency-free NLU helpers for the voice booking agent.

The voice pipeline is deterministic on purpose: Twilio ConversationRelay already
handles speech-to-text and text-to-speech, and the booking tasks for a home
services business are narrow enough that a tested slot-filling state machine is
faster, cheaper, and far more predictable on a live phone call than an LLM.
(An optional LLM hook is documented in README, but is not required to run.)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Service:
    key: str
    label: str
    price_low: int
    price_high: int
    duration_min: int
    keywords: tuple[str, ...]


SERVICES: tuple[Service, ...] = (
    Service(
        "leak", "leak repair", 150, 350, 120,
        ("leak", "leaking", "dripping", "drip", "pipe", "plumbing", "sink", "under the sink",
         "water coming", "water everywhere", "pool of water", "wet spot"),
    ),
    Service(
        "drain", "drain cleaning", 120, 250, 90,
        ("drain", "clog", "clogged", "clogged drain", "slow drain", "slow sink", "shower drain",
         "tub drain", "toilet clogged", "backing up", "smell from sink"),
    ),
    Service(
        "water_heater", "water heater repair or replacement", 250, 1800, 180,
        ("water heater", "hot water", "no hot water", "boiler", "tankless", "water tank"),
    ),
    Service(
        "toilet", "toilet repair or installation", 150, 400, 120,
        ("toilet", "running toilet", "flush", "flushing", "toilet won't flush", "toilet seat"),
    ),
    Service(
        "faucet", "faucet repair or replacement", 130, 300, 90,
        ("faucet", "tap", "shower head", "showerhead", "shower valve", "handle"),
    ),
    Service(
        "heating", "furnace or heating repair", 200, 600, 150,
        ("furnace", "heating", "no heat", "heater", "radiator", "heat pump", "thermostat", "cold house"),
    ),
)

EMERGENCY_PATTERNS = (
    r"\bgas\b", r"smell(s|ing)? gas", r"gas leak", r"\bflood(ed|ing)?\b", r"\bburst\b",
    r"water everywhere", r"no water at all", r"water is shooting", r"pouring out",
)

# ---------------------------------------------------------------------------
# Date / time parsing
# ---------------------------------------------------------------------------

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAY_ALIASES = {"mon": "monday", "tue": "tuesday", "tues": "tuesday", "wed": "wednesday",
                   "thu": "thursday", "thur": "thursday", "thurs": "thursday",
                   "fri": "friday", "sat": "saturday", "sun": "sunday"}

# Three windows per working day. Each window is half-open [start_hour, end_hour).
SLOT_WINDOWS: tuple[tuple[int, int, str], ...] = (
    (8, 11, "8 to 11 AM"),
    (11, 14, "11 AM to 2 PM"),
    (14, 17, "2 to 5 PM"),
    (17, 19, "5 to 7 PM"),
)

# A business is open Monday-Saturday. Sunday is closed.
OPEN_WEEKDAYS = set(range(0, 6))  # date.weekday(): Mon=0 ... Sat=5

_WORD_NUMBERS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}


def _num(token: str) -> int | None:
    token = token.strip().lower()
    if token.isdigit():
        return int(token)
    return _WORD_NUMBERS.get(token)


def normalize(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s:+\-/']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def detect_service(text: str) -> Service | None:
    t = " " + normalize(text) + " "
    best: tuple[int, Service] | None = None
    for svc in SERVICES:
        score = 0
        for kw in svc.keywords:
            if " " + kw + " " in t or kw in t:
                score += len(kw.split())
        # multi-word keyword bonus already counted by word count
        if score and (best is None or score > best[0]):
            best = (score, svc)
    return best[1] if best else None


def is_emergency(text: str) -> bool:
    t = normalize(text)
    return any(re.search(p, t) for p in EMERGENCY_PATTERNS)


def is_gas(text: str) -> bool:
    t = normalize(text)
    return bool(re.search(r"\bgas\b", t))


def parse_yes_no(text: str) -> bool | None:
    t = normalize(text)
    yes = ("yes", "yeah", "yep", "yup", "sure", "ok", "okay", "correct", "right", "that's right",
           "thats right", "sounds good", "please do", "book it", "go ahead", "confirm",
           "absolutely", "definitely", "perfect", "fine", "good")
    no = ("no", "nope", "nah", "wrong", "not right", "change it", "let me change", "incorrect",
          "not correct", "wait")
    if re.search(r"\b(no|nope|nah)\b", t) or any(p in t for p in ("wrong", "incorrect", "not right", "change it")):
        return False
    if any(re.search(r"\b" + re.escape(w) + r"\b", t) for w in yes):
        return True
    return None


@dataclass
class TimePreference:
    """A caller's stated (possibly partial) time preference."""
    day: date | None = None
    window_index: int | None = None  # 0..3 (see SLOT_WINDOWS)
    hour: int | None = None           # explicit hour if the caller named one
    asap: bool = False
    raw: str = ""

    def describe(self) -> str:
        if self.asap:
            return "as soon as possible"
        parts = []
        if self.day:
            parts.append(self.day.strftime("%A, %b %d"))
        if self.hour is not None:
            h = self.hour % 12 or 12
            suffix = "AM" if self.hour < 12 else "PM"
            parts.append(f"{h} {suffix}")
        elif self.window_index is not None:
            parts.append(SLOT_WINDOWS[self.window_index][2])
        return ", ".join(parts) if parts else (self.raw or "any time")


def parse_time_preference(text: str, today: date) -> TimePreference | None:
    """Parse phrases like 'tomorrow morning', 'Thursday at 2pm', 'asap'."""
    raw = text
    t = normalize(text)
    pref = TimePreference(raw=raw)
    found = False

    if re.search(r"\b(asap|as soon as possible|right away|today|right now|now)\b", t):
        pref.asap = "asap" in t or "as soon as possible" in t or "right away" in t or "right now" in t
        if re.search(r"\btoday\b", t):
            pref.day = today
            found = True
        elif pref.asap:
            found = True

    if re.search(r"\btomorrow\b", t):
        pref.day = today + timedelta(days=1)
        found = True
    elif re.search(r"\bday after tomorrow\b", t):
        pref.day = today + timedelta(days=2)
        found = True

    for wd in WEEKDAYS:
        if re.search(r"\b" + wd + r"\b", t):
            delta = (WEEKDAYS.index(wd) - today.weekday()) % 7
            d = today + timedelta(days=delta)
            if delta == 0 and pref.hour is None and pref.window_index is None:
                pass  # today is still valid
            pref.day = d
            found = True
            break
    else:
        for alias, wd in WEEKDAY_ALIASES.items():
            if re.search(r"\b" + alias + r"\b", t):
                delta = (WEEKDAYS.index(wd) - today.weekday()) % 7
                pref.day = today + timedelta(days=delta)
                found = True
                break

    # part of day
    if re.search(r"\b(morning|before noon|early)\b", t):
        pref.window_index = 0
        found = True
    elif re.search(r"\b(afternoon|lunch)\b", t):
        pref.window_index = 2
        found = True
    elif re.search(r"\b(evening|after work|after five|after 5)\b", t):
        pref.window_index = 3
        found = True

    # explicit hour: "2pm", "2 pm", "2:30 pm", "at 2", "10 in the morning"
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)\b", t)
    if m:
        hour = int(m.group(1)) % 12
        if m.group(3).startswith("p"):
            hour += 12
        pref.hour = hour
        found = True
    else:
        m = re.search(r"\b(?:at|around|by)\s+(\d{1,2})\b(?!\s*(?:am|pm|\.|st|nd|rd|th|minutes?|hours?))", t)
        if m:
            hour = int(m.group(1))
            if re.search(r"\bin the (morning|afternoon|evening)\b", t):
                if "afternoon" in t or "evening" in t:
                    if hour < 12:
                        hour += 12
                if "evening" in t and hour < 12:
                    hour += 12
            if 0 <= hour <= 23:
                pref.hour = hour
                found = True
        else:
            # spoken number + "in the morning/afternoon"
            m2 = re.search(r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+(?:o'clock\s*)?(?:in the )?(morning|afternoon|evening)\b", t)
            if m2 and _num(m2.group(1)) is not None:
                hour = _num(m2.group(1))
                if "afternoon" in t or "evening" in t:
                    hour = hour + 12 if hour < 12 else hour
                pref.hour = hour
                found = True

    if pref.hour is not None:
        # map hour into window index
        pref.window_index = hour_to_window(pref.hour)

    if pref.day is not None and pref.day.weekday() == 6:  # closed Sundays -> next Monday
        pref.day = pref.day + timedelta(days=1)

    return pref if found else None


def hour_to_window(hour: int) -> int:
    if hour < 11:
        return 0
    if hour < 14:
        return 1
    if hour < 17:
        return 2
    return 3


# ---------------------------------------------------------------------------
# Slot choice ("the first one", "option 2", "two")
# ---------------------------------------------------------------------------

ORDINALS = {"first": 1, "1st": 1, "one": 1, "1": 1, "option one": 1,
            "second": 2, "2nd": 2, "two": 2, "2": 2, "option two": 2,
            "third": 3, "3rd": 3, "three": 3, "3": 3, "option three": 3,
            "fourth": 4, "4th": 4, "four": 4, "4": 4,
            "fifth": 5, "5th": 5, "five": 5, "5": 5}


def parse_slot_choice(text: str, max_choices: int = 3) -> int | None:
    """Return 1-based index of the chosen option, or None."""
    t = normalize(text)
    # explicit ordinal words first
    for word in ("first", "second", "third", "fourth", "fifth"):
        if re.search(r"\b" + word + r"\b", t):
            idx = ORDINALS[word]
            return idx if idx <= max_choices else None
    m = re.search(r"\boption\s+(\d|one|two|three|four|five)\b", t)
    if m and _num(m.group(1)) is not None:
        idx = _num(m.group(1))
        return idx if 1 <= idx <= max_choices else None
    m = re.search(r"\b(?:number\s+)?(\d)\b", t)
    if m:
        idx = int(m.group(1))
        return idx if 1 <= idx <= max_choices else None
    if re.search(r"\b(one|two|three)\b", t):
        for w in ("one", "two", "three"):
            if re.search(r"\b" + w + r"\b", t):
                idx = ORDINALS[w]
                return idx if idx <= max_choices else None
    return None


# ---------------------------------------------------------------------------
# Phone and name extraction
# ---------------------------------------------------------------------------

def parse_phone(text: str, default_country: str = "US") -> str | None:
    """Return digits-only phone (10 digits for US) or None."""
    t = text.strip()
    # spelled-out digits: "five five five one two three four"
    spelled = t.lower().replace("-", " ")
    tokens = re.findall(r"[a-z]+|\d+", spelled)
    digits = []
    for tok in tokens:
        if tok.isdigit():
            digits.append(tok)
        elif tok in _WORD_NUMBERS and _WORD_NUMBERS[tok] < 10:
            digits.append(str(_WORD_NUMBERS[tok]))
        elif tok == "oh" or tok == "o":
            digits.append("0")
    joined = "".join(digits)
    # If numbers appear as repeated singles like "2 0 6 ..." tokens are already digits
    joined = re.sub(r"\D", "", joined)
    if len(joined) >= 11 and joined.startswith("1"):
        joined = joined[1:]
    if len(joined) >= 10:
        return joined[-10:]
    return None


def parse_name(text: str) -> str | None:
    t = text.strip()
    low = t.lower()
    for pat in (r"(?:my name is|this is|it's|it is|i'm|i am|name is)\s+(.+)",
                r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\.?$"):
        m = re.search(pat, t if pat.startswith("^") else low)
        if m:
            name = m.group(1).strip(" .")
            # original casing if matched on raw
            if pat.startswith("^"):
                name = m.group(1).strip(" .")
            if 1 <= len(name.split()) <= 4 and name not in ("sure", "yes", "no", "okay", "ok"):
                return " ".join(w.capitalize() for w in name.split())
    # fallback: treat short utterance as a name
    words = re.findall(r"[A-Za-z]+", t)
    if 1 <= len(words) <= 4:
        return " ".join(w.capitalize() for w in words)
    return None


# ---------------------------------------------------------------------------
# Emergency classification
# ---------------------------------------------------------------------------

URGENT_KEYWORDS = ("urgent", "emergency", "asap", "right now", "immediately", "no hot water",
                   "flooding", "flooded", "burst", "can't wait", "cannot wait", "today please")


def detect_urgency(text: str) -> bool | None:
    t = normalize(text)
    if any(k in t for k in ("not urgent", "no rush", "no hurry", "can wait", "anytime", "whenever")):
        return False
    if any(k in t for k in URGENT_KEYWORDS):
        return True
    if re.search(r"\b(tomorrow|next week|monday|tuesday|wednesday|thursday|friday|saturday)\b", t):
        return False
    return None


# ---------------------------------------------------------------------------
# Slot generation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Slot:
    day: date
    window_index: int
    start_hour: int
    end_hour: int
    label: str

    @property
    def key(self) -> str:
        return f"{self.day.isoformat()}-{self.window_index}"

    @property
    def human(self) -> str:
        return f"{self.day.strftime('%A, %b %d')}, {self.label}"


def iter_days(start: date, count: int = 14):
    d = start
    n = 0
    while n < count:
        yield d, n
        d += timedelta(days=1)
        n += 1


def candidate_slots(pref: TimePreference | None, today: date, taken: set[str],
                    limit: int = 3, now_hour: float | None = None) -> list[Slot]:
    """Return up to `limit` open slots matching the preference (or the soonest)."""
    out: list[Slot] = []
    pref = pref or TimePreference()

    def add_day(day: date, order: list[int] | None = None) -> None:
        if day.weekday() not in OPEN_WEEKDAYS:
            return
        idxs = order if order is not None else (
            [pref.window_index] if pref.window_index is not None else list(range(len(SLOT_WINDOWS))))
        for i in idxs:
            sh, eh, label = SLOT_WINDOWS[i]
            slot = Slot(day, i, sh, eh, label)
            if slot.key in taken:
                continue
            if now_hour is not None and day == today and sh + 1 <= now_hour:
                # need at least ~1h lead time on the same day
                continue
            out.append(slot)

    if pref.day is not None:
        # requested window first, then the rest of that day, then following open days
        if pref.window_index is not None:
            add_day(pref.day, [pref.window_index])
            add_day(pref.day, [i for i in range(len(SLOT_WINDOWS)) if i != pref.window_index])
        else:
            add_day(pref.day)
        d = pref.day + timedelta(days=1)
        while len(out) < limit and (d - today).days <= 30:
            add_day(d)
            d += timedelta(days=1)
    else:
        for d, _ in iter_days(today):
            add_day(d)
            if len(out) >= limit:
                break

    return out[:limit]
