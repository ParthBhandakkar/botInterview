"""Interview craft classification (no network)."""

import unittest

from interview_coach import question_kind, reply_hint, with_turn_coaching
from search_ai import needs_web_search


class QuestionKindTests(unittest.TestCase):
    def test_question_kind_coding(self):
        self.assertEqual(question_kind("How would you reverse a binary tree?"), "coding")
        self.assertEqual(question_kind("Let's do a system design for a chat app."), "system_design")
        self.assertEqual(question_kind("Tell me about yourself."), "intro")
        self.assertEqual(question_kind("Tell me about a time you failed."), "behavioral")

    def test_company_and_closing(self):
        self.assertEqual(question_kind("Why do you want to work here?"), "why_us")
        self.assertEqual(question_kind("Do you have any questions for us?"), "closing")
        self.assertEqual(question_kind("What are your salary expectations?"), "salary")

    def test_case_and_tooling_kinds(self):
        self.assertEqual(
            question_kind("How would you structure a diagnostic issue tree?"),
            "case",
        )
        self.assertEqual(
            question_kind("You're given 40 messy inputs. How would you synthesize them?"),
            "case",
        )
        self.assertEqual(
            question_kind("In Excel, how would you flag outliers with IQR fences?"),
            "tooling",
        )
        hint = reply_hint("How would you structure a retention issue tree?")
        self.assertIn("case", hint)
        self.assertIn("bucket", hint)


class ReplyHintTests(unittest.TestCase):
    def test_hint_names_the_kind_and_is_not_empty(self):
        hint = reply_hint("What is your greatest weakness?")
        self.assertIn("weakness", hint)
        self.assertIn("humblebrag", hint)

    def test_coaching_block_is_marked_unspoken(self):
        text = with_turn_coaching("BASE", "Hello")
        self.assertIn("never speak these words", text)
        self.assertIn("BASE", text)


class SearchWithCoachingTests(unittest.TestCase):
    def test_company_fit_and_pay_search(self):
        self.assertTrue(needs_web_search("Why do you want to work here?"))
        self.assertTrue(needs_web_search("Why should we hire you?"))
        self.assertTrue(needs_web_search("What are your salary expectations?"))
        self.assertTrue(needs_web_search("Do you have any questions for us?"))

    def test_stories_still_skip_search(self):
        self.assertFalse(needs_web_search("Tell me about yourself."))
        self.assertFalse(needs_web_search("Tell me about a time you failed."))

    def test_case_and_tooling_do_not_search(self):
        self.assertFalse(needs_web_search("How would you structure a diagnostic issue tree?"))
        self.assertFalse(needs_web_search("In Excel how would you implement IQR fences?"))
