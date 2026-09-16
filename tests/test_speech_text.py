"""Tests for spoken-text cleanup (no TTS, no network)."""

import unittest

from llm_engine import spoken_delta_text
from speech_text import (
    clip_spoken_text,
    pop_sentences,
    speakable_overlay_answer,
    strip_speech_markup,
)


class StripSpeechMarkupTests(unittest.TestCase):
    def test_drops_harmony_and_stage_tags(self):
        raw = "<|channel|>analysis<|message|>plan<|channel|>final<|message|>Hello, I'm Ashutosh."
        self.assertEqual(strip_speech_markup(raw), "Hello, I'm Ashutosh.")

    def test_drops_smile_brackets_and_markdown(self):
        raw = "[smile] **Hello** (laughs) there."
        self.assertEqual(strip_speech_markup(raw), "Hello there.")

    def test_straightens_unicode_punctuation(self):
        self.assertEqual(strip_speech_markup("I\u2019m Ashutosh."), "I'm Ashutosh.")

    def test_drops_surrogates_that_break_utf8(self):
        raw = "I'm focused on AI" + "\udc90" + "-driven solutions."
        cleaned = strip_speech_markup(raw)
        cleaned.encode("utf-8")
        self.assertIn("AI", cleaned)
        self.assertIn("driven", cleaned)
        self.assertNotIn("\udc90", cleaned)

    def test_unicode_hyphen_becomes_ascii(self):
        self.assertEqual(
            strip_speech_markup("AI\u2010driven solutions."),
            "AI-driven solutions.",
        )


class ClipSpokenTextTests(unittest.TestCase):
    def test_strips_before_clipping(self):
        text = "[wave] Hello, I am Ashutosh Shukla."
        self.assertEqual(clip_spoken_text(text), "Hello, I am Ashutosh Shukla.")


class SpeakableOverlayAnswerTests(unittest.TestCase):
    def test_turns_resume_bullets_into_one_spoken_line(self):
        raw = (
            "- Ashutosh Shukla – Machine Learning Engineer\n"
            "- founder at **AI makes Possible**.\n"
        )
        spoken = speakable_overlay_answer(raw)
        self.assertNotIn("*", spoken)
        self.assertNotIn("\n", spoken)
        self.assertTrue(spoken.startswith("Ashutosh Shukla"))
        self.assertIn("AI makes Possible", spoken)

    def test_keeps_spoken_pauses(self):
        spoken = speakable_overlay_answer("I built that...and it still ships today.")
        self.assertIn(" ... ", spoken)


class PopSentencesTests(unittest.TestCase):
    def test_pops_complete_sentences(self):
        ready, rest = pop_sentences("Hello. I am Ashutosh")
        self.assertEqual(ready, ["Hello."])
        self.assertEqual(rest, "I am Ashutosh")

    def test_holds_incomplete_text(self):
        ready, rest = pop_sentences("Hello, I am")
        self.assertEqual(ready, [])
        self.assertEqual(rest, "Hello, I am")


class SpokenDeltaTests(unittest.TestCase):
    def test_ignores_reasoning_only_delta(self):
        class Delta:
            content = None
            reasoning = "hidden chain"

        self.assertEqual(spoken_delta_text(Delta()), "")

    def test_keeps_content(self):
        class Delta:
            content = "Hello."

        self.assertEqual(spoken_delta_text(Delta()), "Hello.")

    def test_joins_multipart_content(self):
        class Delta:
            content = [{"type": "text", "text": "Hello, "}, {"type": "text", "text": "I'm Ashutosh."}]

        self.assertEqual(spoken_delta_text(Delta()), "Hello, I'm Ashutosh.")


if __name__ == "__main__":
    unittest.main()
