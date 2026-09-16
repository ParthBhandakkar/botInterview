"""Session notes file layout (no network)."""

import os
import tempfile
import unittest
from datetime import datetime

from answer_format import parse_answer_card
from session_notes import (
    NOTES_PROMPT,
    append_card,
    append_transcript,
    fallback_notes,
    new_session_dir,
    notes_messages,
    overlay_log_path,
    read_transcript,
    slug_company,
    trim_transcript,
    write_notes_file,
)


class SessionNotesTests(unittest.TestCase):
    def test_slug_and_dir(self):
        self.assertEqual(slug_company("AI makes Possible"), "ai-makes-possible")
        with tempfile.TemporaryDirectory() as tmp:
            import session_notes
            import session_config

            old = session_config.SESSIONS_DIR
            try:
                session_config.SESSIONS_DIR = tmp
                path = new_session_dir("Acme", now=datetime(2026, 9, 11, 16, 50))
                self.assertTrue(os.path.isdir(path))
                self.assertIn("20260911-1650-acme", path)
            finally:
                session_config.SESSIONS_DIR = old

    def test_append_read_and_notes_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            append_transcript(tmp, "Interviewer", "Who are you?", elapsed_s=75)
            card = parse_answer_card("QUESTION: Who are you?\nANSWER: I'm Ashutosh.")
            append_card(tmp, card)
            text = read_transcript(tmp)
            self.assertIn("[01:15]", text)
            self.assertIn("Who are you?", text)
            self.assertIn("Ashutosh", text)
            self.assertTrue(overlay_log_path(tmp).endswith("overlay.log"))
            messages = notes_messages(text, company="Acme", title="MLE")
            self.assertEqual(messages[0]["content"], NOTES_PROMPT)
            self.assertIn("Acme", messages[1]["content"])
            path = write_notes_file(tmp, "## Key points\n- Hello")
            self.assertTrue(os.path.isfile(path))
            with open(path, encoding="utf-8") as handle:
                self.assertIn("Key points", handle.read())

    def test_trim_and_fallback_notes(self):
        huge = "x" * 20000
        trimmed = trim_transcript(huge, max_chars=100)
        self.assertTrue(trimmed.startswith("[transcript truncated]"))
        self.assertEqual(len(trimmed), len("[transcript truncated]\n") + 100)
        notes = fallback_notes(
            "[01:15] Interviewer: How would you structure a diagnostic issue tree?\n"
            "Interviewer: Thanks.\n",
            company="MicroOne",
            title="Analyst",
        )
        self.assertIn("MicroOne", notes)
        self.assertIn("diagnostic issue tree", notes)
        self.assertIn("transcript.txt", notes)
