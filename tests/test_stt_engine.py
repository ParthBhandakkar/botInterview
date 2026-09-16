"""Unit tests for overlay STT helpers (no network, no microphone)."""

import unittest
from unittest.mock import patch

from stt_engine import (
    OVERLAY_LISTEN_ON_LAUNCH,
    capture_backend_name,
    pcm_is_quiet,
    resample_to_16k,
    should_warn_silence,
)
from transcriber import DEFAULT_PAUSE_S, UTTERANCE_END_MS


class PcmHelperTests(unittest.TestCase):
    def test_silence_is_quiet(self):
        self.assertTrue(pcm_is_quiet(b"\x00\x00" * 400))

    def test_loud_pcm_is_not_quiet(self):
        loud = bytes([0xFF, 0x7F] * 400)
        self.assertFalse(pcm_is_quiet(loud))

    def test_same_rate_resample_is_identity(self):
        pcm = b"\x01\x00\x02\x00"
        out, state = resample_to_16k(pcm, 16000)
        self.assertEqual(out, pcm)
        self.assertIsNone(state)

    def test_upsample_8k_to_16k_roughly_doubles(self):
        pcm = bytes(8000 * 2)
        out, _state = resample_to_16k(pcm, 8000)
        self.assertGreater(len(out), 30000)
        self.assertLess(len(out), 34000)


class CaptureBackendTests(unittest.TestCase):
    def test_backend_name_is_deepgram(self):
        with patch("stt_engine.DEEPGRAM_API_KEY", "dg-test"):
            self.assertEqual(capture_backend_name(), "Deepgram Nova-3")
        with patch("stt_engine.DEEPGRAM_API_KEY", ""):
            self.assertEqual(capture_backend_name(), "Deepgram Nova-3")

    def test_overlay_listens_from_launch(self):
        self.assertTrue(OVERLAY_LISTEN_ON_LAUNCH)

    def test_pause_waits_out_mid_sentence_breaths(self):
        self.assertEqual(DEFAULT_PAUSE_S, 1.5)
        self.assertEqual(UTTERANCE_END_MS, 1500)
        self.assertLessEqual(UTTERANCE_END_MS, 5000)


class SilenceWatchdogTests(unittest.TestCase):
    def test_warns_after_quiet_window(self):
        self.assertTrue(should_warn_silence(10.0, last_loud=0.0, last_warn=0.0))

    def test_no_warn_right_after_loud_audio(self):
        self.assertFalse(should_warn_silence(5.0, last_loud=4.5, last_warn=0.0))

    def test_throttles_repeat_warnings(self):
        self.assertFalse(should_warn_silence(20.0, last_loud=0.0, last_warn=18.0))
        self.assertTrue(should_warn_silence(34.0, last_loud=0.0, last_warn=18.0))


if __name__ == "__main__":
    unittest.main()
