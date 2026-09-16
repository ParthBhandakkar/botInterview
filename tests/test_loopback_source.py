"""Unit tests for WASAPI loopback device scoring (no hardware open)."""

import unittest
from unittest.mock import MagicMock, patch

from loopback_source import (
    QuestionCapture,
    is_loopback_entry,
    pick_loopback_device,
    score_loopback_entry,
)


def _dev(name, index=0, channels=2, loopback=True):
    return {
        "name": name,
        "index": index,
        "maxInputChannels": channels,
        "isLoopbackDevice": loopback,
        "defaultSampleRate": 48000,
    }


class LoopbackScoringTests(unittest.TestCase):
    def test_skips_non_loopback_and_tv(self):
        self.assertFalse(is_loopback_entry(_dev("Headphones (WH-1000XM4)", loopback=False)))
        self.assertEqual(
            score_loopback_entry(_dev("LG TV SSCR2 [Loopback]"), "LG TV SSCR2"),
            -1,
        )
        self.assertEqual(
            score_loopback_entry(_dev("Digital Output [Loopback]"), "Digital Output"),
            -1,
        )

    def test_prefers_default_xm4_headphones_over_broadcast(self):
        speaker = "Headphones (WH-1000XM4)"
        xm4 = _dev("Headphones (WH-1000XM4) [Loopback]", index=22)
        broadcast = _dev("Speakers (NVIDIA Broadcast) [Loopback]", index=8)
        hands = _dev("Headset (WH-1000XM4 Hands-Free) [Loopback]", index=9)
        picked = pick_loopback_device([broadcast, hands, xm4], speaker)
        self.assertEqual(picked["index"], 22)

    def test_does_not_prefer_hands_free_when_speakers_are_stereo(self):
        speaker = "Headphones (WH-1000XM4)"
        xm4 = score_loopback_entry(
            _dev("Headphones (WH-1000XM4) [Loopback]"), speaker
        )
        hands = score_loopback_entry(
            _dev("Headset (WH-1000XM4 Hands-Free) [Loopback]"), speaker
        )
        self.assertGreater(xm4, hands)

    def test_empty_device_list(self):
        self.assertIsNone(pick_loopback_device([], "Headphones (WH-1000XM4)"))


class QuestionCaptureFallbackTests(unittest.TestCase):
    def test_prefers_process_loopback(self):
        process = MagicMock()
        process.kind = "PROCESS"
        process_instance = MagicMock()
        process_instance.__enter__.return_value = process
        with patch("loopback_source.ProcessLoopbackSource", return_value=process_instance):
            with QuestionCapture() as source:
                self.assertIs(source, process_instance)

    def test_loopback_fallback_keeps_process_error(self):
        process_instance = MagicMock()
        process_instance.__enter__.side_effect = RuntimeError("name 'c_wchar_p' is not defined")
        loop_instance = MagicMock()
        loop_instance.kind = "LOOPBACK"
        with patch("loopback_source.ProcessLoopbackSource", return_value=process_instance):
            with patch("loopback_source.WasapiLoopbackSource", return_value=loop_instance):
                with QuestionCapture() as source:
                    self.assertIs(source, loop_instance)
                    self.assertIn("c_wchar_p", source.capture_warnings[0])

    def test_falls_back_to_mic_and_records_error(self):
        process_instance = MagicMock()
        process_instance.__enter__.side_effect = RuntimeError("process loopback failed")
        loop_instance = MagicMock()
        loop_instance.__enter__.side_effect = RuntimeError("No WASAPI loopback device")
        mic_inner = MagicMock()
        mic_inner.kind = "MIC"
        mic_instance = MagicMock()
        mic_instance.__enter__.return_value = mic_inner
        with patch("loopback_source.ProcessLoopbackSource", return_value=process_instance):
            with patch("loopback_source.WasapiLoopbackSource", return_value=loop_instance):
                with patch("loopback_source.SoundDeviceMicrophone", return_value=mic_instance):
                    with QuestionCapture() as source:
                        self.assertIs(source, mic_instance)
                        self.assertIn("process loopback failed", source.loopback_error)
                        self.assertIn("No WASAPI loopback device", source.loopback_error)
