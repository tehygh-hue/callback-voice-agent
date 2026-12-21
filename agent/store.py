"""File-backed persistence for bookings and call logs (no database needed).

Everything lives in DATA_DIR as newline-delimited JSON so the demo can run on a
free single-instance host and survive restarts. Swap for Postgres/SQLite in
production; the interface is deliberately small.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Booking:
    id: str
    created_at: str
    call_sid: str
    name: str
    phone: str
    address: str
    service_key: str
    service_label: str
    urgent: bool
    slot_key: str
    slot_human: str
    price_low: int
    price_high: int
    status: str = "booked"
    notes: str = ""
    transcript: list[dict] = field(default_factory=list)


class Store:
    def __init__(self, data_dir: str | os.PathLike | None = None):
        self.dir = Path(data_dir or os.environ.get("DATA_DIR", "data"))
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.bookings_path = self.dir / "bookings.jsonl"
        self.calls_path = self.dir / "calls.jsonl"

    # -- bookings ---------------------------------------------------------
    def all_bookings(self) -> list[dict]:
        return self._read_jsonl(self.bookings_path)

    def taken_slot_keys(self) -> set[str]:
        return {b["slot_key"] for b in self.all_bookings() if b.get("status") == "booked"}

    def add_booking(self, booking: dict) -> dict:
        with self._lock:
            self._append_jsonl(self.bookings_path, booking)
        return booking

    # -- calls ------------------------------------------------------------
    def add_call(self, call: dict) -> None:
        with self._lock:
            self._append_jsonl(self.calls_path, call)

    def all_calls(self) -> list[dict]:
        return self._read_jsonl(self.calls_path)

    def summary(self) -> dict:
        calls = self.all_calls()
        bookings = self.all_bookings()
        answered = len(calls)
        booked_calls = len({c.get("call_sid") for c in calls if c.get("outcome") == "booked"})
        return {
            "calls_answered": answered,
            "bookings": len(bookings),
            "booked_calls": booked_calls,
            "booking_rate": round(booked_calls / answered, 3) if answered else 0.0,
            "recent_bookings": bookings[-10:][::-1],
            "recent_calls": calls[-10:][::-1],
        }

    # -- io ---------------------------------------------------------------
    @staticmethod
    def _read_jsonl(path: Path) -> list[dict]:
        if not path.exists():
            return []
        out = []
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return out

    @staticmethod
    def _append_jsonl(path: Path, obj: dict) -> None:
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def new_booking_id() -> str:
    return "BK-" + uuid.uuid4().hex[:6].upper()
