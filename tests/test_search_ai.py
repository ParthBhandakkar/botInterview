"""Unit tests for overlay web-search gating (no network)."""

import unittest

from search_ai import needs_web_search


class NeedsWebSearchTests(unittest.TestCase):
    def test_greetings_do_not_search(self):
        self.assertFalse(needs_web_search("Hello, who are you?"))
        self.assertFalse(needs_web_search("Tell me about yourself."))

    def test_behavioral_does_not_search(self):
        self.assertFalse(needs_web_search("Tell me about a time you failed."))

    def test_current_company_facts_search(self):
        self.assertTrue(needs_web_search("What is the latest news at Google this week?"))
        self.assertTrue(needs_web_search("Who is the current CEO of NVIDIA?"))
        self.assertTrue(needs_web_search("Why do you want to work here?"))

    def test_about_yourself_does_not_search(self):
        self.assertFalse(needs_web_search("What do you know about yourself?"))
        self.assertFalse(needs_web_search("Tell me about a recent project."))

    def test_hire_and_closing_search(self):
        self.assertTrue(needs_web_search("Why should we hire you?"))
        self.assertTrue(needs_web_search("Do you have any questions for us?"))

    def test_roleplay_ceo_does_not_search(self):
        self.assertFalse(
            needs_web_search(
                "When your audience is split CEO wants impact, CTO wants technical risk, "
                "how do you tailor one deck?"
            )
        )
        self.assertFalse(needs_web_search("Thank you for your time today."))
        self.assertFalse(needs_web_search("Now imagine the CEO asks, what should I do next?"))

    def test_case_roleplay_does_not_search(self):
        self.assertFalse(needs_web_search("How would you structure a diagnostic issue tree?"))
        self.assertFalse(needs_web_search("In Excel, flag outliers with a pivot."))
