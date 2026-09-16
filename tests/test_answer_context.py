"""Tests for spoken-answer context and read-time helpers."""

import unittest

from answer_context import (
    build_spoken_messages,
    last_interviewer_lines,
    read_label,
    read_seconds,
)


class AnswerContextTests(unittest.TestCase):
    def test_keeps_last_three_sentences(self):
        text = (
            "When you face an ambiguous problem, what tree do you use? "
            "Walk me through a recent case. "
            "And how would you rank them when the data is noisy?"
        )
        excerpt = last_interviewer_lines(text, limit=2)
        self.assertIn("rank them", excerpt)
        self.assertNotIn("ambiguous problem", excerpt)

    def test_spoken_messages_include_follow_up_context(self):
        messages = build_spoken_messages(
            "SYS",
            "And how would you rank them?",
            transcript_tail="How do you pick insights for leadership. And how would you rank them?",
            last_card_text="QUESTION: pick insights\nANSWER: I score on impact.",
        )
        self.assertEqual(messages[0]["content"], "SYS")
        user = messages[1]["content"]
        self.assertIn("Latest question", user)
        self.assertIn("rank them", user)
        self.assertIn("do not repeat", user)
        self.assertIn("I score on impact", user)

    def test_read_time_uses_150_wpm(self):
        text = " ".join(["word"] * 150)
        self.assertEqual(read_seconds(text), 60)
        self.assertEqual(read_label("one two three"), "~1s read")
        self.assertEqual(read_seconds(""), 0)
