"""Calendar parsing and auth-state helpers (no live Google)."""

import unittest
from unittest.mock import MagicMock

from calendar_dialog import auth_state_label, participant_rows, selected_event_payload
from calendar_source import CalendarError, parse_calendar_event, refresh_or_error


class CalendarParseTests(unittest.TestCase):
    def test_all_day_and_missing_attendees(self):
        event = parse_calendar_event(
            {
                "id": "e1",
                "summary": "Acme loop",
                "start": {"date": "2026-09-20"},
                "end": {"date": "2026-09-21"},
                "organizer": {"displayName": "Pat", "email": "pat@acme.com"},
            }
        )
        self.assertEqual(event.start, "2026-09-20")
        self.assertEqual(event.attendee_names, [])
        self.assertEqual(event.company_domains, ["acme.com"])
        self.assertNotIn("pat@acme.com", event.description)

    def test_names_only_and_opt_in(self):
        event = parse_calendar_event(
            {
                "id": "e2",
                "summary": "Loop",
                "start": {"dateTime": "2026-09-20T15:00:00Z"},
                "attendees": [
                    {"displayName": "Zara Khan", "email": "zara@acme.com"},
                    {"email": "hidden@acme.com"},
                ],
            },
            researched_names=["Zara Khan"],
        )
        payload = selected_event_payload(event, ["Zara Khan"])
        self.assertEqual(event.attendee_names, ["Zara Khan"])
        self.assertEqual(payload["researched_names"], ["Zara Khan"])
        blob = str(payload)
        self.assertNotIn("zara@acme.com", blob)
        rows = participant_rows(event, ["Zara Khan"])
        self.assertTrue(rows[0]["research"])

    def test_expired_and_revoked(self):
        with self.assertRaises(CalendarError):
            refresh_or_error(None)
        creds = MagicMock()
        creds.valid = False
        creds.expired = True
        creds.refresh_token = None
        with self.assertRaises(CalendarError):
            refresh_or_error(creds)

    def test_auth_labels(self):
        self.assertIn("not installed", auth_state_label(available=False))
        self.assertIn("google_client.json", auth_state_label(available=True, client=False))
        self.assertIn("Connect", auth_state_label(available=True, client=True, token=False))
        self.assertIn("connected", auth_state_label(available=True, client=True, token=True).lower())
