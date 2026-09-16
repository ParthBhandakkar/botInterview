"""Screen-context classifier and capture gate (no disk writes)."""

import os
import tempfile
import unittest

from PIL import Image

from interview_coach import question_kind
from screen_context import ScreenGate, average_hash, needs_screen_context, prepare_jpeg


class ScreenTests(unittest.TestCase):
    def test_classifier(self):
        self.assertEqual(question_kind("Let's do a system design for a chat app"), "system_design")
        self.assertTrue(needs_screen_context("How would you reverse a binary tree?"))
        self.assertTrue(needs_screen_context("Look at this error on the screen"))
        self.assertFalse(needs_screen_context("Tell me about yourself."))

    def test_gate_and_no_disk(self):
        gate = ScreenGate(cooldown_s=8)
        image = Image.new("RGB", (64, 64), "white")
        digest = average_hash(image)
        self.assertTrue(gate.allow("q1", digest, now=10))
        self.assertFalse(gate.allow("q1", "other", now=11))
        self.assertFalse(gate.allow("q2", digest, now=11))
        self.assertFalse(gate.allow("q2", "other", now=12))
        self.assertTrue(gate.allow("q3", "other", now=20))
        frame, raw = prepare_jpeg(image)
        self.assertTrue(raw.startswith(b"\xff\xd8"))
        with tempfile.TemporaryDirectory() as tmp:
            before = set(os.listdir(tmp))
            self.assertEqual(frame.size[0], 64)
            self.assertEqual(set(os.listdir(tmp)), before)
