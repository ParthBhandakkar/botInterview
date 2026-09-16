"""Unit tests for microphone device scoring (no hardware open)."""

import unittest

from mic_source import score_input_device, score_output_device


class ScoreInputDeviceTests(unittest.TestCase):
    def test_skips_stereo_mix_and_loopback(self):
        self.assertEqual(score_input_device("Stereo Mix (Realtek USB Audio)", "Windows WDM-KS", 2), -1)
        self.assertEqual(score_input_device("Headphones (WH-1000XM4) [Loopback]", "Windows WASAPI", 2), -1)

    def test_headset_wdmks_beats_realtek(self):
        headset = score_input_device(
            "Headset (WH-1000XM4 Hands-Free)",
            "Windows WDM-KS",
            1,
        )
        realtek = score_input_device("Microphone (Realtek USB Audio)", "Windows WDM-KS", 2)
        mme = score_input_device("Headset (WH-1000XM4)", "MME", 2)
        self.assertGreater(headset, realtek)
        self.assertGreater(headset, mme)

    def test_ignores_output_only(self):
        self.assertEqual(score_input_device("Headphones (WH-1000XM4)", "Windows WDM-KS", 0), -1)


class ScoreOutputDeviceTests(unittest.TestCase):
    def test_skips_broadcast_and_tv(self):
        self.assertEqual(score_output_device("Speakers (NVIDIA Broadcast)", "Windows WASAPI", 2), -1)
        self.assertEqual(score_output_device("LG TV SSCR2", "Windows WASAPI", 2), -1)

    def test_xm4_headphones_beat_hands_free(self):
        headphones = score_output_device("Headphones (WH-1000XM4)", "Windows WASAPI", 2)
        hfp = score_output_device("Headset Hands-Free (WH-1000XM4)", "Windows WDM-KS", 1)
        self.assertGreater(headphones, hfp)
        self.assertGreater(headphones, 0)
