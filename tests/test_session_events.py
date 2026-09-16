"""Append-only events and mock speaker routing (no network)."""

import os
import tempfile
import unittest

from session_events import (
    append_event,
    load_events,
    loopback_route,
    new_event,
    self_mic_route,
    write_status,
)


class EventTests(unittest.TestCase):
    def test_truncated_line_and_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            append_event(tmp, new_event("speech", elapsed_s=1.5, speaker="Interviewer", text="Hello?"))
            path = os.path.join(tmp, "events.jsonl")
            with open(path, "a", encoding="utf-8") as handle:
                handle.write('{"type": "speech", "text":')
            events = load_events(tmp)
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["type"], "speech")
            write_status(tmp, debrief_status="pending")
            self.assertTrue(os.path.isfile(os.path.join(tmp, "status.json")))

    def test_routing(self):
        live = loopback_route(None)
        self.assertEqual(live["speaker"], "Interviewer")
        self.assertTrue(live["use_gate"])
        take = loopback_route("take")
        self.assertIsNone(take["speaker"])
        self.assertFalse(take["feed_avatar"])
        give = loopback_route("give")
        self.assertTrue(give["feed_avatar"])
        self.assertEqual(self_mic_route("take")["speaker"], "Candidate")
        self.assertTrue(self_mic_route("take")["feed_avatar"])
        self.assertFalse(self_mic_route("give")["feed_avatar"])
        self.assertNotEqual(self_mic_route(None)["speaker"], "Interviewer")
