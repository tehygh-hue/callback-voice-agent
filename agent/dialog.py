"""Deterministic slot-filling dialog manager for the voice booking agent.

The agent answers an after-hours call for a home-services business, captures the
job details, offers real openings, books the slot, and produces a structured
booking record that the dashboard and SMS summary use.

Design goals
------------
* Every turn is a pure function of (state, caller text) -> response text.
  No network calls, no LLM, fully unit-testable.
* Never leaves the caller hanging: unknown input gets a focused retry, not an
  error. Emergency / gas smell gets immediate safety advice.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

from . import nlu
from .nlu import Service, Slot, TimePreference
from .store import Booking, new_booking_id

# States
S_SERVICE = "ask_service"
S_EMERGENCY = "safety_gas"
S_URGENCY = "ask_urgency"
S_TIME = "ask_time"
S_OFFER = "offer_slots"
S_NAME = "ask_name"
S_PHONE_CID = "confirm_caller_id"
S_PHONE = "ask_phone"
S_ADDRESS = "ask_address"
S_CONFIRM = "confirm"
S_CHANGE = "change_menu"
S_DONE = "done"
S_ABANDONED = "abandoned"


@dataclass
class Business:
    name: str = "Harbor Plumbing & Heating"
    area: str = "the greater metro area, about 30 miles around downtown"
    hours_text: str = "Monday through Saturday, 8 AM to 7 PM"
    warranty: str = "a 12-month workmanship warranty on every repair"


@dataclass
class Turn:
    text: str
    state: str
    end: bool = False
    booking: dict | None = None


@dataclass
class BookingDialogState:
    """Mutable conversation state for one phone call."""
    state: str = S_SERVICE
    service: Service | None = None
    urgent: bool | None = None
    emergency: bool = False
    pref: TimePreference | None = None
    slot: Slot | None = None
    offered: list[Slot] = field(default_factory=list)
    name: str | None = None
    phone: str | None = None
    address: str | None = None
    last_question: str = ""
    transcript: list[dict] = field(default_factory=list)
    pending_time: TimePreference | None = None


WELCOME = (
    "Thanks for calling {biz} after hours. I can take down your details and book a "
    "technician for you right now. What's going on — a leak, a clogged drain, water heater, "
    "toilet, or something else?"
)

_Q_SERVICE = ("What's going on — a leak, a clogged drain, water heater, toilet, or something else?")
_Q_URGENCY = "Is it urgent, like water is actively leaking, or can it wait a day or two?"
_Q_TIME = ("What day and time works best for you? We're open {hours}.")
_Q_NAME = "May I have your name?"
_Q_PHONE = "What's the best phone number to reach you?"
_Q_ADDRESS = "What's the service address?"


class BookingDialog:
    def __init__(self, business: Business | None = None, today: date | None = None,
                 now_hour: float | None = None, taken: set[str] | None = None,
                 caller_id: str | None = None, call_sid: str | None = None):
        self.biz = business or Business()
        self.today = today or date.today()
        self.now_hour = now_hour
        self.taken: set[str] = set(taken or ())
        self.caller_id = caller_id
        self.call_sid = call_sid or ""
        self.s = BookingDialogState(last_question=self.welcome())

    # ------------------------------------------------------------------ api
    def welcome(self) -> str:
        return WELCOME.format(biz=self.biz.name)

    def handle(self, text: str) -> Turn:
        text = (text or "").strip()
        self.s.transcript.append({"role": "caller", "text": text})
        if self.s.state in (S_DONE, S_ABANDONED):
            return self._reply("Thanks again. Goodbye.", end=True)

        t = nlu.normalize(text)

        # Caller wants out.
        if re.search(r"\b(cancel|never mind|nevermind|stop|goodbye|bye|hang up)\b", t):
            self.s.state = S_ABANDONED
            return self._reply("No problem — nothing has been booked. Call us back any time. Goodbye.",
                               end=True)

        # FAQ anywhere in the funnel (unless we are in a slot-choice state and the
        # utterance is clearly an ordinal pick).
        faq = self._faq_answer(t)
        if faq and not (self.s.state == S_OFFER and nlu.parse_slot_choice(text, len(self.s.offered))):
            return self._reply(faq + " " + self.s.last_question)

        handler = getattr(self, f"_on_{self.s.state}", None)
        if handler is None:
            self.s.state = S_SERVICE
            return self._on_ask_service(text, t)
        return handler(text, t)

    # -------------------------------------------------------------- helpers
    def _reply(self, text: str, end: bool = False, booking: dict | None = None) -> Turn:
        self.s.transcript.append({"role": "agent", "text": text})
        return Turn(text=text, state=self.s.state, end=end, booking=booking)

    def _ask(self, state: str, text: str) -> Turn:
        self.s.state = state
        self.s.last_question = text
        return self._reply(text)

    def _faq_answer(self, t: str) -> str | None:
        svc = self.s.service
        if re.search(r"\b(how much|how expensive|what.*cost|price|pricing|charge|fee|estimate|quote)\b", t):
            if svc:
                return (f"For {svc.label}, most jobs run between ${svc.price_low} and ${svc.price_high}, "
                        f"and you get an exact quote on site before any work starts. There's no call-out fee.")
            return ("Most jobs run between $120 and $400, and bigger jobs like water heaters go up to $1,800. "
                    "You get an exact quote on site before any work starts, and there's no call-out fee.")
        if re.search(r"\b(what are your hours|hours of operation|your hours|are you open|when do you (open|close)|what time do you (open|close)|closing time|open on (sunday|saturday)|open (sunday|saturday))\b", t):
            return (f"We're open {self.biz.hours_text}. Sundays are for emergency calls only.")
        if re.search(r"\b(where|area|service area|location|come out to|travel)\b", t):
            return f"We cover {self.biz.area}."
        if re.search(r"\b(warranty|guarantee|guaranteed)\b", t):
            return f"Every repair comes with {self.biz.warranty}."
        if re.search(r"\b(card|credit|visa|mastercard|cash|check|payment|pay)\b", t) and re.search(r"\b(take|accept|pay|card|check)\b", t):
            return "We take card, cash, or check when the job is done."
        if re.search(r"\b(are you (a )?(person|human|robot|real)|is this (a|an) (robot|ai|bot))\b", t):
            return ("I'm the after-hours virtual assistant for the business — I can book a technician for you right now, "
                    "and the office will confirm by text.")
        return None

    def _offer(self, slots: list[Slot]) -> Turn:
        self.s.offered = slots
        self.s.state = S_OFFER
        if not slots:
            txt = ("It looks like we're fully booked for a while. I can take your details and have the office "
                   "call you back to schedule. " + _Q_NAME)
            self.s.state = S_NAME
            self.s.last_question = _Q_NAME
            return self._reply(txt)
        phrases = [f"{s.human}" for s in slots]
        if len(phrases) == 1:
            q = f"I can do {phrases[0]}. Does that work for you?"
        elif len(phrases) == 2:
            q = f"I can do {phrases[0]}, or {phrases[1]}. Which works better?"
        else:
            q = f"I can do {phrases[0]}, {phrases[1]}, or {phrases[2]}. Which one works best?"
        self.s.last_question = q
        return self._reply(q)

    def _pick_slot(self, pref: TimePreference | None) -> Turn:
        slots = nlu.candidate_slots(pref, self.today, self.taken, limit=3, now_hour=self.now_hour)
        if pref and pref.hour is not None and slots:
            want_window = nlu.hour_to_window(pref.hour)
            same = [s for s in slots if s.window_index == want_window]
            if same:
                slots = same + [s for s in slots if s not in same][:2]
        if pref and pref.day and slots:
            # Put slots on the requested day first (candidate_slots already does).
            pass
        return self._offer(slots)

    # -------------------------------------------------------------- states
    def _on_ask_service(self, text: str, t: str) -> Turn:
        if nlu.is_gas(text):
            self.s.emergency = True
            self.s.state = S_EMERGENCY
            return self._reply(
                "If you smell gas, leave the building right away and call 911, then call your gas utility "
                "from outside. I'm flagging this as an emergency for our technician. " + _Q_TIME.format(hours=self.biz.hours_text))

        svc = nlu.detect_service(text)
        if svc is None:
            return self._ask(S_SERVICE, "Sorry, I didn't catch that. " + _Q_SERVICE)
        self.s.service = svc

        # The caller may have given urgency/time in the same breath.
        urg = nlu.detect_urgency(text)
        if urg is not None:
            self.s.urgent = urg
        pref = nlu.parse_time_preference(text, self.today)
        if pref is not None:
            self.s.pending_time = pref

        if self.s.urgent is None:
            return self._ask(S_URGENCY, f"Got it — {svc.label}. " + _Q_URGENCY)

        if self.s.pending_time is not None:
            self.s.pref = self.s.pending_time
            return self._pick_slot(self.s.pref)

        if self.s.urgent:
            return self._ask(S_TIME, "Got it. I'll mark it as urgent, so you're first in line. "
                                     + _Q_TIME.format(hours=self.biz.hours_text))
        return self._ask(S_TIME, _Q_TIME.format(hours=self.biz.hours_text))

    def _on_safety_gas(self, text: str, t: str) -> Turn:
        if nlu.parse_yes_no(text) is False:
            self.s.state = S_TIME
            return self._ask(S_TIME, _Q_TIME.format(hours=self.biz.hours_text))
        return self._ask(S_TIME, _Q_TIME.format(hours=self.biz.hours_text))

    def _on_ask_urgency(self, text: str, t: str) -> Turn:
        urg = nlu.detect_urgency(text)
        if urg is None:
            urg = nlu.parse_yes_no(text)
        if urg is None:
            return self._ask(S_URGENCY, "Just so I prioritize it right — " + _Q_URGENCY)
        self.s.urgent = bool(urg)
        pref = nlu.parse_time_preference(text, self.today)
        if pref is not None:
            self.s.pref = pref
            return self._pick_slot(self.s.pref)
        if self.s.urgent:
            return self._ask(S_TIME, "Thanks. I'll mark it urgent, so you're first in line. "
                                     + _Q_TIME.format(hours=self.biz.hours_text))
        return self._ask(S_TIME, _Q_TIME.format(hours=self.biz.hours_text))

    def _on_ask_time(self, text: str, t: str) -> Turn:
        pref = nlu.parse_time_preference(text, self.today)
        if pref is None:
            # maybe they answered "yes" to nothing useful, or named a day poorly
            return self._ask(S_TIME, "I didn't quite get the day or time. " + _Q_TIME.format(hours=self.biz.hours_text))
        self.s.pref = pref
        return self._pick_slot(pref)

    def _on_offer_slots(self, text: str, t: str) -> Turn:
        n = len(self.s.offered)
        idx = nlu.parse_slot_choice(text, n)
        if idx:
            self.s.slot = self.s.offered[idx - 1]
            if self.s.name:
                return self._go_address_or_next()
            return self._ask(S_NAME, f"Great, {self.s.slot.human} is yours. " + _Q_NAME)
        # caller restated a time preference
        pref = nlu.parse_time_preference(text, self.today)
        if pref is not None and (pref.day is not None or pref.window_index is not None or pref.asap):
            self.s.pref = pref
            return self._pick_slot(pref)
        if nlu.parse_yes_no(text) is True and n == 1:
            self.s.slot = self.s.offered[0]
            return self._ask(S_NAME, _Q_NAME)
        return self._ask(S_OFFER, "Sorry — please pick the first, second, or third option. " + self.s.last_question)

    def _go_address_or_next(self) -> Turn:
        if not self.s.address:
            return self._ask(S_ADDRESS, _Q_ADDRESS)
        return self._confirm()

    def _on_ask_name(self, text: str, t: str) -> Turn:
        name = nlu.parse_name(text)
        if not name:
            return self._ask(S_NAME, "Sorry, what name should I put the booking under?")
        self.s.name = name
        if self.caller_id:
            pretty = _pretty_phone(self.caller_id)
            return self._ask(S_PHONE_CID, f"Thanks, {name}. I have the number you're calling from as {pretty}. "
                                          f"Is that the best number to reach you?")
        return self._ask(S_PHONE, f"Thanks, {name}. " + _Q_PHONE)

    def _on_confirm_caller_id(self, text: str, t: str) -> Turn:
        yn = nlu.parse_yes_no(text)
        if yn is True:
            self.s.phone = _digits(self.caller_id or "")
            return self._ask(S_ADDRESS, _Q_ADDRESS)
        if yn is False:
            return self._ask(S_PHONE, _Q_PHONE)
        # maybe they just said a number instead
        p = nlu.parse_phone(text)
        if p:
            self.s.phone = p
            return self._ask(S_ADDRESS, _Q_ADDRESS)
        return self._ask(S_PHONE_CID, "Is the number you're calling from the best one to reach you — yes or no?")

    def _on_ask_phone(self, text: str, t: str) -> Turn:
        p = nlu.parse_phone(text)
        if not p:
            return self._ask(S_PHONE, "Could you say that number again, a digit at a time?")
        self.s.phone = p
        return self._ask(S_ADDRESS, _Q_ADDRESS)

    def _on_ask_address(self, text: str, t: str) -> Turn:
        addr = text.strip(" .,!?")
        if len(addr) < 4 or not re.search(r"[A-Za-z0-9가-힣]", addr):
            return self._ask(S_ADDRESS, "What's the full service address, including the street number?")
        self.s.address = addr
        return self._confirm()

    def _confirm(self) -> Turn:
        s = self.s
        assert s.service and s.slot and s.name and s.phone and s.address
        summary = (f"Let me confirm. {s.name}, {s.service.label} at {s.address}. "
                   f"We'll come {s.slot.human}. Estimated price is ${s.service.price_low} to "
                   f"${s.service.price_high}, with no call-out fee. Is that all correct?")
        return self._ask(S_CONFIRM, summary)

    def _on_confirm(self, text: str, t: str) -> Turn:
        yn = nlu.parse_yes_no(text)
        if yn is True:
            return self._book()
        if yn is False:
            return self._ask(S_CHANGE, "Sorry about that. What would you like to change — the time, the address, "
                                       "your name, or the phone number?")
        return self._ask(S_CONFIRM, "Is that all correct — yes or no?")

    def _on_change_menu(self, text: str, t: str) -> Turn:
        if re.search(r"\b(time|day|slot|schedule|when|appointment)\b", t):
            self.s.slot = None
            return self._ask(S_TIME, "No problem. " + _Q_TIME.format(hours=self.biz.hours_text))
        if re.search(r"\b(address|street|location|place)\b", t):
            return self._ask(S_ADDRESS, _Q_ADDRESS)
        if re.search(r"\b(name|spelling)\b", t):
            return self._ask(S_NAME, _Q_NAME)
        if re.search(r"\b(phone|number)\b", t):
            return self._ask(S_PHONE, _Q_PHONE)
        if re.search(r"\b(service|problem|issue|job|leak|drain|water heater|toilet|faucet|heating)\b", t):
            return self._ask(S_SERVICE, _Q_SERVICE)
        # caller just stated the corrected thing ("make it Friday")
        pref = nlu.parse_time_preference(text, self.today)
        if pref is not None:
            self.s.slot = None
            self.s.pref = pref
            return self._pick_slot(pref)
        return self._ask(S_CHANGE, "What would you like to change — the time, the address, your name, or the phone number?")

    def _book(self) -> Turn:
        s = self.s
        assert s.service and s.slot and s.name and s.phone and s.address
        bid = new_booking_id()
        self.taken.add(s.slot.key)
        self.s.state = S_DONE
        msg = (f"You're all set, {s.name}. Your booking number is {bid}. "
               f"{_capitalize(s.service.label)} is booked for {s.slot.human}. "
               f"The office will text you a reminder. Thanks for calling {self.biz.name} — goodbye!")
        t = self._reply(msg, end=True)
        b = Booking(
            id=bid,
            created_at=datetime.now().isoformat(timespec="seconds"),
            call_sid=self.call_sid,
            name=s.name,
            phone=s.phone,
            address=s.address,
            service_key=s.service.key,
            service_label=s.service.label,
            urgent=bool(s.urgent),
            slot_key=s.slot.key,
            slot_human=s.slot.human,
            price_low=s.service.price_low,
            price_high=s.service.price_high,
            transcript=[dict(x) for x in s.transcript],
        )
        t.booking = b.__dict__.copy()
        return t


def _capitalize(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


def _digits(s: str) -> str:
    d = re.sub(r"\D", "", s)
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d


def _pretty_phone(s: str) -> str:
    d = _digits(s)
    if len(d) == 10:
        return f"({d[:3]}) {d[3:6]}-{d[6:]}"
    return s
