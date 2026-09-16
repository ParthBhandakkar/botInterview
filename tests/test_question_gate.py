"""Question-gate merge / hold / fire cases from live transcripts."""

import unittest

from question_gate import (
    HOLD_QUESTION_S,
    QuestionGate,
    looks_complete,
    looks_incomplete,
    looks_like_ack,
)


class LooksCompleteTests(unittest.TestCase):
    def test_short_garbage_question_mark_is_incomplete(self):
        self.assertFalse(looks_complete("in leg?"))

    def test_who_are_you_is_complete(self):
        self.assertTrue(looks_complete("Who are you?"))
        self.assertTrue(looks_complete("What's your name?"))

    def test_hanging_how_is_incomplete(self):
        self.assertFalse(looks_complete("Okay. Then tell me how"))

    def test_mid_comma_clause_is_incomplete(self):
        clause = "When you face an ambiguous business problem,"
        self.assertTrue(looks_incomplete(clause))
        self.assertFalse(looks_complete(clause))

    def test_for_example_tail_is_incomplete(self):
        text = "what issue tree do you default to, for example"
        self.assertTrue(looks_incomplete(text))
        self.assertFalse(looks_complete(text))

    def test_ack_is_not_a_question(self):
        self.assertTrue(looks_like_ack("Thanks. That's helpful context."))
        self.assertTrue(looks_like_ack("That's a solid synthesis."))
        self.assertFalse(looks_complete("Got it."))

    def test_imperative_give_is_complete(self):
        self.assertTrue(looks_complete("Give me an example of a conflict you handled."))
        self.assertTrue(looks_complete("Alright. Give me an example of a conflict you handled."))


class QuestionGateTests(unittest.TestCase):
    def test_merges_fragment_then_rest_of_coding_question(self):
        gate = QuestionGate(hold_s=3.5)
        self.assertIsNone(gate.on_final("Okay. Then tell me how", now=10.0))
        self.assertIsNone(gate.on_final("reverse a binary tree.", now=11.0))
        self.assertIsNone(gate.flush(now=13.0))
        fired = gate.flush(now=14.6)
        self.assertIsNotNone(fired)
        self.assertIn("binary tree", fired.lower())
        self.assertIn("tell me how", fired.lower())

    def test_waits_out_mid_paragraph_pauses(self):
        gate = QuestionGate(hold_s=3.5, extend_s=7.0)
        self.assertIsNone(gate.on_final("When you face an ambiguous business problem,", now=1.0))
        self.assertIsNone(gate.flush(now=3.0))
        self.assertIsNone(
            gate.on_final("what issue at a tree structure do you default to, for example,", now=3.2)
        )
        self.assertIsNone(gate.on_final("profitability,", now=5.0))
        self.assertIsNone(
            gate.on_final(
                "growth, operational, and what are the first three branches you lay out?",
                now=6.5,
            )
        )
        self.assertIsNone(gate.flush(now=8.0))
        fired = gate.flush(now=10.2)
        self.assertIsNotNone(fired)
        self.assertIn("ambiguous business problem", fired.lower())
        self.assertIn("first three branches", fired.lower())

    def test_question_mark_uses_short_hold(self):
        gate = QuestionGate()
        gate.on_final("What's your name?", now=1.0)
        self.assertIsNone(gate.flush(now=1.0 + HOLD_QUESTION_S - 0.3))
        self.assertEqual(gate.flush(now=1.0 + HOLD_QUESTION_S + 0.2), "What's your name?")

    def test_interim_speech_extends_hold(self):
        gate = QuestionGate()
        gate.on_final("What's your name?", now=1.0)
        gate.note_speech(now=2.5)
        self.assertIsNone(gate.flush(now=4.0))
        self.assertIsNotNone(gate.flush(now=4.8))

    def test_acks_do_not_fire(self):
        gate = QuestionGate(hold_s=3.5, extend_s=7.0)
        gate.on_final("Thanks.", now=1.0)
        gate.on_final("That's helpful context.", now=2.0)
        self.assertIsNone(gate.flush(now=6.0))
        self.assertIsNone(gate.flush(now=10.0))

    def test_in_leg_does_not_fire(self):
        gate = QuestionGate()
        self.assertIsNone(gate.on_final("in leg?", now=1.0))
        self.assertIsNone(gate.flush(now=3.0))
        self.assertIsNone(gate.flush(now=10.0))

    def test_long_statement_fires_after_fallback(self):
        gate = QuestionGate(hold_s=3.5, extend_s=7.0)
        fragment = "we shipped the world model last quarter on consumer GPUs yesterday night"
        self.assertFalse(looks_complete(fragment))
        self.assertIsNone(gate.on_final(fragment, now=1.0))
        self.assertIsNone(gate.flush(now=6.0))
        fired = gate.flush(now=8.1)
        self.assertIsNotNone(fired)
        self.assertIn("world model", fired.lower())

    def test_late_continuation_merges_after_fire(self):
        gate = QuestionGate()
        gate.on_final("How would you structure a diagnostic issue tree?", now=1.0)
        fired = gate.flush(now=3.4)
        self.assertIsNotNone(fired)
        gate.mark_answered(fired, now=3.4)
        extra = gate.on_final("without rerunning the full backtest?", now=5.0)
        self.assertIsNotNone(extra)
        self.assertIn("diagnostic", extra.lower())
        self.assertIn("backtest", extra.lower())

    def test_imperative_give_fires(self):
        gate = QuestionGate()
        gate.on_final("Give me an example of a conflict you handled.", now=1.0)
        fired = gate.flush(now=4.6)
        self.assertIsNotNone(fired)
        self.assertIn("conflict", fired.lower())

    def test_hold_status_while_waiting(self):
        gate = QuestionGate()
        gate.on_final("What's your name?", now=1.0)
        status = gate.hold_status(now=2.0)
        self.assertIsNotNone(status)
        self.assertIn("Waiting", status)

    def test_dedupes_repeat(self):
        gate = QuestionGate(hold_s=3.5)
        q = "What's your name?"
        self.assertIsNone(gate.on_final(q, now=1.0))
        self.assertEqual(gate.flush(now=4.6), q)
        gate.mark_answered(q, now=4.6)
        self.assertIsNone(gate.on_final(q, now=5.0))
        self.assertIsNone(gate.flush(now=9.0))

    def test_manual_window_includes_held_text(self):
        gate = QuestionGate()
        gate.on_final("Okay. Then tell me how", now=20.0)
        window = gate.recent_window(now=21.0)
        self.assertIn("tell me how", window.lower())
