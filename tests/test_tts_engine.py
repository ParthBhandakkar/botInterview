"""Overlay TTS busy-state helpers (no GPU, no sidecar)."""

import unittest

from tts_engine import TTSEngine, speech_in_flight


class SpeechInFlightTests(unittest.TestCase):
    def test_idle_when_nothing_is_queued_or_playing(self):
        self.assertFalse(speech_in_flight(0, False, True, True))

    def test_pending_decode_keeps_the_mic_closed(self):
        self.assertTrue(speech_in_flight(1, False, True, True))

    def test_queue_or_playback_counts(self):
        self.assertTrue(speech_in_flight(0, False, False, True))
        self.assertTrue(speech_in_flight(0, False, True, False))
        self.assertTrue(speech_in_flight(0, True, True, True))

    def test_overlay_construct_does_not_start_gpu_sidecars(self):
        engine = TTSEngine(on_status=lambda *_a, **_k: None)
        self.assertFalse(engine.is_ready)
        self.assertFalse(engine.speech_enabled)
        self.assertFalse(engine._threads_started)


if __name__ == "__main__":
    unittest.main()
