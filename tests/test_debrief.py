"""Debrief metrics, fallback bands, and trend eligibility (no network)."""

import os
import tempfile
import unittest

from debrief_engine import chunk_transcript, fallback_debrief, generate_debrief
from debrief_metrics import summarize_metrics
from debrief_window import next_practice_label, trend_eligibility
from job_workspace_ui import last_session_dir, research_banner, workspace_rows, workspace_tab_bodies
from job_profile import JobProfile
from session_events import append_event, new_event


class DebriefTests(unittest.TestCase):
    def test_not_enough_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            append_event(tmp, new_event("speech", speaker="Interviewer", text="Why us?"))
            payload = fallback_debrief(tmp, transcript="Interviewer: Why us?")
            self.assertEqual(payload["status"], "not_enough_evidence")
            self.assertIsNone(payload["estimated_trend"])
            self.assertEqual(payload["bands"]["clarity"], "not_enough_evidence")

    def test_metrics_and_chunks(self):
        events = [
            {"type": "speech", "speaker": "Interviewer", "text": "Tell me about a time?"},
            {
                "type": "speech",
                "speaker": "Candidate",
                "text": "I led the launch and cut latency by 30 percent um",
                "response_start": 0,
                "response_end": 20,
            },
        ]
        metrics = summarize_metrics(events)
        self.assertTrue(metrics["candidate_speech"])
        self.assertGreater(metrics["mean_answer_words"], 5)
        self.assertEqual(len(chunk_transcript("x" * 30, max_chars=10)), 3)
        with tempfile.TemporaryDirectory() as tmp:
            for event in events:
                append_event(tmp, event)
            payload = generate_debrief(tmp, sleeper=lambda _s: None)
            self.assertIn(payload["status"], ("complete", "not_enough_evidence"))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "debrief.json")))

    def test_trends_and_workspace_helpers(self):
        self.assertFalse(trend_eligibility([{"session_type": "live"}])["eligible"])
        self.assertTrue(
            trend_eligibility(
                [{"session_type": "live", "estimated_trend": 40}, {"session_type": "live", "estimated_trend": 55}]
            )["eligible"]
        )
        self.assertIn("practice", next_practice_label({"weakest": "specificity"}))
        rows = workspace_rows([JobProfile(profile_id="a", company="Acme", title="MLE")])
        self.assertEqual(rows[0]["label"], "Acme — MLE")
        banner = research_banner({"status": "partial", "sources": [1, 2], "updated_at": "now"})
        self.assertTrue(banner["can_start"])
        self.assertEqual(banner["source_count"], 2)
        tabs = workspace_tab_bodies(
            JobProfile(profile_id="a", company="Acme", title="MLE", session_summaries=[{"date": "2026-09-16"}]),
            {"brief_markdown": "Acme brief", "claims": [{"text": "Ships widgets", "citation_ids": ["s1"]}]},
            {"requirements": [{"fit": "strong", "text": "Python", "evidence": "Built overlay"}]},
        )
        self.assertEqual(set(tabs), {"Brief", "Fit", "Questions", "Stories", "Sources", "Sessions"})
        self.assertIn("Ships widgets", tabs["Brief"])
        self.assertIn("Python", tabs["Fit"])
        self.assertEqual(
            last_session_dir(
                JobProfile(
                    session_summaries=[
                        {"session_dir": "a"},
                        {"debrief_status": "pending", "session_dir": "b"},
                    ]
                )
            ),
            "b",
        )
