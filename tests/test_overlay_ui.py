"""Overlay placement and prefs merge (no live Tk window)."""

import unittest

from overlay_card import code_spans
from overlay_layout import (
    BAR_H,
    PREFS_VERSION,
    TRANSCRIPT_H,
    chrome_height,
    default_placement,
    merge_overlay_prefs,
)
from answer_context import read_label, read_seconds
from question_gate import QuestionGate
from session_dialog import _docs_label


class OverlayLayoutTests(unittest.TestCase):
    def test_default_placement_is_top_center(self):
        geom = default_placement(1920, 1080)
        self.assertEqual(geom["y"], 12)
        self.assertLess(geom["h"], 120)
        self.assertAlmostEqual(geom["x"] + geom["w"] / 2, 960, delta=2)

    def test_idle_height_is_toolbar_plus_transcript(self):
        self.assertEqual(chrome_height(False), BAR_H + TRANSCRIPT_H)
        self.assertEqual(chrome_height(True), BAR_H)
        self.assertGreater(chrome_height(False, panel=True), 400)
        self.assertGreater(chrome_height(False, conversation=True), BAR_H + TRANSCRIPT_H)

    def test_old_prefs_reset_huge_corner_box(self):
        merged = merge_overlay_prefs(
            {
                "prefs_version": 1,
                "x": 80,
                "y": 80,
                "w": 920,
                "h": 520,
                "opacity": 0.9,
            },
            1920,
            1080,
        )
        self.assertEqual(merged["prefs_version"], PREFS_VERSION)
        self.assertEqual(merged["opacity"], 0.9)
        self.assertEqual(merged["y"], 12)
        self.assertLess(merged["h"], 120)
        self.assertFalse(merged["collapsed"])

    def test_v2_keeps_saved_geometry(self):
        merged = merge_overlay_prefs(
            {
                "prefs_version": PREFS_VERSION,
                "x": 10,
                "y": 20,
                "w": 800,
                "h": 90,
                "opacity": 0.7,
                "collapsed": True,
            },
            1920,
            1080,
        )
        self.assertEqual(merged["x"], 10)
        self.assertEqual(merged["y"], 20)
        self.assertTrue(merged["collapsed"])


class SessionDialogCopyTests(unittest.TestCase):
    def test_empty_drop_zone_copy(self):
        self.assertIn("click to choose", _docs_label([]))

    def test_named_files(self):
        label = _docs_label([r"C:\docs\one.pdf", r"C:\docs\two.txt"])
        self.assertIn("2 file(s)", label)
        self.assertIn("one.pdf", label)


class OverlayCardTests(unittest.TestCase):
    def test_code_spans_fallback_is_nonempty(self):
        spans = code_spans("print(1)", "python")
        self.assertTrue(spans)
        self.assertTrue(any("print" in chunk for chunk, _color in spans))


class OverlayHoldMetaTests(unittest.TestCase):
    def test_read_time_label(self):
        self.assertEqual(read_seconds(" ".join(["w"] * 75)), 30)
        self.assertIn("s read", read_label("one two three four"))

    def test_hold_strip_copy(self):
        gate = QuestionGate()
        gate.on_final("What's your name?", now=1.0)
        status = gate.hold_status(now=3.1)
        self.assertIn("Waiting for the interviewer to finish", status)
        self.assertIn("s", status)


if __name__ == "__main__":
    unittest.main()
