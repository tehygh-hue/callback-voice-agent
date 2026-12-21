"""Unit tests for NLU + the booking dialog (no network, deterministic clock)."""

import unittest
from datetime import date

from agent import nlu
from agent.dialog import (BookingDialog, Business, S_ABANDONED, S_CONFIRM, S_DONE, S_OFFER,
                          S_PHONE, S_SERVICE, S_TIME)

TODAY = date(2026, 12, 21)  # Monday


class NluTests(unittest.TestCase):
    def test_service_detection(self):
        self.assertEqual(nlu.detect_service("my kitchen sink is leaking").key, "leak")
        self.assertEqual(nlu.detect_service("the drain is clogged in the bathroom").key, "drain")
        self.assertEqual(nlu.detect_service("I have no hot water").key, "water_heater")
        self.assertEqual(nlu.detect_service("the toilet won't flush").key, "toilet")
        self.assertEqual(nlu.detect_service("my furnace stopped working").key, "heating")
        self.assertEqual(nlu.detect_service("the shower head is broken").key, "faucet")
        self.assertIsNone(nlu.detect_service("um hello there"))

    def test_emergency(self):
        self.assertTrue(nlu.is_emergency("I smell gas in the basement"))
        self.assertTrue(nlu.is_gas("smell gas"))
        self.assertTrue(nlu.is_emergency("a pipe burst and it's flooding"))
        self.assertFalse(nlu.is_emergency("my sink is dripping"))

    def test_time_parsing(self):
        p = nlu.parse_time_preference("tomorrow morning", TODAY)
        self.assertEqual(p.day, date(2026, 12, 22))
        self.assertEqual(p.window_index, 0)

        p = nlu.parse_time_preference("Thursday at 2pm", TODAY)
        self.assertEqual(p.day, date(2026, 12, 24))
        self.assertEqual(p.hour, 14)
        self.assertEqual(p.window_index, 2)

        p = nlu.parse_time_preference("as soon as possible", TODAY)
        self.assertTrue(p.asap)

        p = nlu.parse_time_preference("Friday afternoon", TODAY)
        self.assertEqual(p.day, date(2026, 12, 25))
        self.assertEqual(p.window_index, 2)

        p = nlu.parse_time_preference("at 9 in the morning", TODAY)
        self.assertEqual(p.hour, 9)
        self.assertEqual(p.window_index, 0)

        # Sunday -> next Monday (closed Sundays)
        p = nlu.parse_time_preference("Sunday morning", TODAY)
        self.assertEqual(p.day.weekday(), 0)

        self.assertIsNone(nlu.parse_time_preference("hmm not sure yet", TODAY))

    def test_phone_parsing(self):
        self.assertEqual(nlu.parse_phone("2 0 6 5 5 5 0 1 2 3"), "2065550123")
        self.assertEqual(nlu.parse_phone("206-555-0123"), "2065550123")
        self.assertEqual(nlu.parse_phone("my number is two zero six five five five zero one two three"),
                         "2065550123")
        self.assertEqual(nlu.parse_phone("+1 206 555 0123"), "2065550123")
        self.assertIsNone(nlu.parse_phone("call me later"))

    def test_slot_choice(self):
        self.assertEqual(nlu.parse_slot_choice("the second one"), 2)
        self.assertEqual(nlu.parse_slot_choice("option 3"), 3)
        self.assertEqual(nlu.parse_slot_choice("first"), 1)
        self.assertEqual(nlu.parse_slot_choice("two please"), 2)
        self.assertIsNone(nlu.parse_slot_choice("tomorrow afternoon"))

    def test_yes_no(self):
        self.assertTrue(nlu.parse_yes_no("yes that's right"))
        self.assertFalse(nlu.parse_yes_no("no, that's wrong"))
        self.assertIsNone(nlu.parse_yes_no("hmm"))


class DialogTests(unittest.TestCase):
    def make(self, caller_id="+12065550142", taken=None):
        return BookingDialog(Business(), today=TODAY, now_hour=9.0,
                             taken=set(taken or ()), caller_id=caller_id, call_sid="CA-test-1")

    def test_happy_path_with_caller_id(self):
        d = self.make()
        t = d.handle("my kitchen sink is leaking")
        self.assertEqual(d.s.state, "ask_urgency")
        self.assertTrue(t.text.startswith("Got it"))

        t = d.handle("it's urgent, water is everywhere")
        self.assertEqual(d.s.state, S_TIME)
        self.assertTrue(d.s.urgent)

        t = d.handle("tomorrow morning")
        self.assertEqual(d.s.state, S_OFFER)
        self.assertIn("Tuesday, Dec 22", t.text)
        self.assertIn("8 to 11 AM", t.text)

        t = d.handle("the first one")
        self.assertEqual(d.s.state, "ask_name")

        t = d.handle("my name is Jane Doe")
        self.assertEqual(d.s.state, "confirm_caller_id")
        self.assertIn("(206) 555-0142", t.text)

        t = d.handle("yes")
        self.assertEqual(d.s.state, "ask_address")

        t = d.handle("123 Main Street, Seattle")
        self.assertEqual(d.s.state, S_CONFIRM)
        self.assertIn("Jane Doe", t.text)
        self.assertIn("leak repair", t.text)
        self.assertIn("Tuesday, Dec 22", t.text)

        t = d.handle("yes, that's correct")
        self.assertTrue(t.end)
        self.assertEqual(d.s.state, S_DONE)
        b = t.booking
        self.assertIsNotNone(b)
        self.assertEqual(b["name"], "Jane Doe")
        self.assertEqual(b["phone"], "2065550142")
        self.assertEqual(b["address"], "123 Main Street, Seattle")
        self.assertEqual(b["service_key"], "leak")
        self.assertEqual(b["slot_key"], "2026-12-22-0")
        self.assertTrue(b["urgent"])
        self.assertTrue(b["id"].startswith("BK-"))

    def test_phone_spelled_when_no_caller_id(self):
        d = self.make(caller_id=None)
        d.handle("my toilet is running")
        d.handle("no, it can wait")
        d.handle("Wednesday morning")
        d.handle("option 1")
        d.handle("Bob")
        self.assertEqual(d.s.state, S_PHONE)
        t = d.handle("two zero six, five five five, one two three four")
        self.assertEqual(d.s.state, "ask_address")
        self.assertEqual(d.s.phone, "2065551234")

    def test_faq_mid_flow_keeps_state(self):
        d = self.make()
        d.handle("my drain is clogged")
        state = d.s.state
        t = d.handle("how much will it cost?")
        self.assertIn("$120", t.text)
        self.assertEqual(d.s.state, state)  # did not lose its place
        self.assertIn("Is it urgent", t.text)  # re-asked the pending question

    def test_gas_safety_flow(self):
        d = self.make()
        t = d.handle("I smell gas in the kitchen")
        self.assertIn("911", t.text)
        self.assertTrue(d.s.emergency)

    def test_closed_sunday_moves_to_monday(self):
        d = self.make()
        d.handle("my faucet is dripping")
        d.handle("not urgent")
        t = d.handle("Sunday morning")
        self.assertIn("Monday, Dec 28", t.text)

    def test_change_slot_at_confirm(self):
        d = self.make()
        for utterance in ("my water heater is broken", "no it can wait", "tomorrow morning",
                          "first one", "Sam", "yes", "9 Oak Ave"):
            d.handle(utterance)
        self.assertEqual(d.s.state, S_CONFIRM)
        t = d.handle("no")
        self.assertEqual(d.s.state, "change_menu")
        t = d.handle("change the time")
        self.assertEqual(d.s.state, S_TIME)
        t = d.handle("Friday at 2 pm")
        self.assertEqual(d.s.state, S_OFFER)
        self.assertIn("Friday, Dec 25", t.text)
        self.assertIn("2 to 5 PM", t.text)
        t = d.handle("first one")
        self.assertEqual(d.s.state, S_CONFIRM)  # name/phone/address kept

    def test_cancel(self):
        d = self.make()
        t = d.handle("never mind")
        self.assertTrue(t.end)
        self.assertEqual(d.s.state, S_ABANDONED)

    def test_unrecognized_service_reprompts(self):
        d = self.make()
        t = d.handle("uh hello")
        self.assertEqual(d.s.state, S_SERVICE)
        self.assertIn("didn't catch", t.text)

    def test_taken_slot_is_skipped(self):
        d = self.make(taken={"2026-12-22-0"})
        d.handle("my sink is leaking")
        d.handle("not urgent")
        t = d.handle("tomorrow morning")
        self.assertIn("Tuesday, Dec 22, 11 AM to 2 PM", t.text)  # morning taken -> next window same day


if __name__ == "__main__":
    unittest.main()
