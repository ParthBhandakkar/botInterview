"""Parser tests for overlay answer cards."""

import unittest

from answer_format import CardHistory, card_plain_text, parse_answer_card


SAMPLE = """
QUESTION: How would you reverse a string in Java?
ANSWER: I'd use StringBuilder ... then call reverse and toString.
KEY STEPS:
- Use StringBuilder.reverse()
- Or two pointers on a char array
- O(n) time, O(n) extra for the builder
CODE (java):
public static String reverse(String s) {
    return new StringBuilder(s).reverse().toString();
}
"""


class ParseAnswerCardTests(unittest.TestCase):
    def test_parses_full_contract(self):
        card = parse_answer_card(SAMPLE)
        self.assertIn("reverse a string", card.question.lower())
        self.assertIn("StringBuilder", card.answer)
        self.assertIn(" ... ", card.answer)
        self.assertGreaterEqual(len(card.key_steps), 2)
        self.assertIn("StringBuilder", card.code)
        self.assertEqual(card.code_lang, "java")

    def test_missing_code_is_ok(self):
        raw = "QUESTION: Who are you?\nANSWER: I'm Ashutosh Shukla.\nKEY STEPS:\n- Name and role"
        card = parse_answer_card(raw)
        self.assertEqual(card.code, "")
        self.assertIn("Ashutosh", card.answer)

    def test_plain_text_becomes_answer(self):
        card = parse_answer_card("I'm Ashutosh, a machine learning engineer.")
        self.assertIn("Ashutosh", card.answer)
        self.assertEqual(card.code, "")

    def test_markdown_noise_on_headings(self):
        raw = "**QUESTION:** Hello\n**ANSWER:** I'm Ashutosh.\n```python\nprint(1)\n```"
        card = parse_answer_card(raw)
        self.assertEqual(card.question, "Hello")
        self.assertIn("Ashutosh", card.answer)


class CardHistoryTests(unittest.TestCase):
    def test_prev_next_and_copy_dump(self):
        hist = CardHistory()
        a = parse_answer_card("QUESTION: A\nANSWER: First.")
        b = parse_answer_card("QUESTION: B\nANSWER: Second.")
        hist.add(a)
        hist.add(b)
        self.assertEqual(hist.current().question, "B")
        self.assertEqual(hist.prev().question, "A")
        self.assertTrue(hist.can_next())
        self.assertIn("First", card_plain_text(a))
