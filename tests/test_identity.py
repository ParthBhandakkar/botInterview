"""Tests for local identity paths, dots clone prompt, and MuseTalk idle frames."""

import os
import tempfile
import unittest
import wave
from unittest.mock import patch

import numpy as np

from avatar_portrait import SittingIdentity
from identity import (
    DOTS_DIR,
    DOTS_PROMPT_SECONDS,
    IDENTITY_DIR,
    MODELS_DIR,
    dots_clone_voice_path,
    dots_python,
    musetalk_python,
    portrait_path,
    sitting_video_path,
    voice_path,
    _trim_wav_to_seconds,
    _wav_seconds,
)
from identity_capture import first_incomplete_step, trim_pcm_silence, voice_input_settings
from identity_script import (
    PAGE_SECONDS,
    VOICE_SECONDS,
    clone_prompt_text,
    full_voice_script,
    page_for_elapsed,
    voice_pages,
)
from PIL import Image
from speech_text import clip_spoken_text
from tts_engine import expected_speech_seconds
from lipsync_sidecar import sidecar_command as musetalk_sidecar_command
from tts_sidecar import MAX_GENERATE_LENGTH, generate_patch_budget, sidecar_command


class IdentityPathTests(unittest.TestCase):
    def test_identity_lives_inside_repo(self):
        self.assertIn("assets", IDENTITY_DIR)
        self.assertIn("models", MODELS_DIR)
        self.assertTrue(IDENTITY_DIR.endswith("identity"))
        self.assertTrue(DOTS_DIR.endswith("dots-tts-mf"))
        python = dots_python()
        self.assertTrue(python is None or os.path.isfile(python))
        muse_py = musetalk_python()
        self.assertTrue(muse_py is None or os.path.isfile(muse_py))

    def test_missing_identity_returns_none(self):
        if not portrait_path():
            self.assertIsNone(portrait_path())
        if not voice_path():
            self.assertIsNone(voice_path())
            self.assertIsNone(dots_clone_voice_path())
        if not sitting_video_path():
            self.assertIsNone(sitting_video_path())


class SittingIdentityTests(unittest.TestCase):
    def test_neural_clip_is_shown_instead_of_idle(self):
        actor = SittingIdentity(80, 100)
        actor._frames = [Image.new("RGB", (80, 100), "#00aa00")]
        actor._index = 0
        red = Image.new("RGB", (80, 100), "#ff0000")
        actor.set_neural_clip([red], fps=25)
        out = actor.frame(True)
        self.assertEqual(out.getpixel((5, 2)), (255, 0, 0))
        actor.clear_neural_clip()
        out = actor.frame(True)
        self.assertEqual(out.getpixel((5, 2)), (0, 170, 0))

    def test_talking_does_not_advance_idle_clip(self):
        actor = SittingIdentity(80, 100)
        if len(actor._frames) < 2:
            self.skipTest("need a sitting clip with more than one frame")
        actor._index = 0
        actor.frame(True)
        self.assertEqual(actor._index, 0)

    def test_clip_spoken_text_keeps_short_answers(self):
        self.assertEqual(clip_spoken_text("I led the Kafka pipeline."), "I led the Kafka pipeline.")

    def test_clip_spoken_text_stops_at_a_sentence(self):
        words = ["word"] * 90
        words[40] = "done."
        clipped = clip_spoken_text(" ".join(words), max_words=80)
        self.assertLessEqual(len(clipped.split()), 80)
        self.assertTrue(clipped.endswith("."))

    def test_expected_speech_seconds_grows_with_words(self):
        short = expected_speech_seconds("Sorry about that.")
        long = expected_speech_seconds("I am Ashutosh Shukla " * 12)
        self.assertGreater(long, short)
        self.assertLessEqual(long, 18.0)
        self.assertGreaterEqual(short, 2.0)

    def test_empty_sitting_identity(self):
        actor = SittingIdentity(80, 100)
        if portrait_path() or sitting_video_path():
            self.assertTrue(actor.is_custom)
            frame = actor.frame(False)
            self.assertIsNotNone(frame)
            self.assertEqual(frame.size, (80, 100))
        else:
            self.assertFalse(actor.is_custom)
            self.assertIsNone(actor.frame(True))

    def test_long_wav_can_be_trimmed_to_dots_prompt(self):
        handle, path = tempfile.mkstemp(suffix=".wav")
        os.close(handle)
        dest = path + ".trim.wav"
        try:
            with wave.open(path, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(8000)
                wav.writeframes(bytes([1, 0] * 8000 * 20))
            _trim_wav_to_seconds(path, dest, DOTS_PROMPT_SECONDS)
            self.assertAlmostEqual(_wav_seconds(dest), DOTS_PROMPT_SECONDS, delta=0.05)
        finally:
            os.remove(path)
            if os.path.isfile(dest):
                os.remove(dest)


class VoiceInputSettingsTests(unittest.TestCase):
    def test_unpacks_one_device_row_not_a_list(self):
        row = (90, 7, "Headset Mic", "Windows WDM-KS", 1, 48000)
        with patch("identity_capture.best_input_device", return_value=row):
            device, rate = voice_input_settings(16000)
        self.assertEqual(device, 7)
        self.assertEqual(rate, 48000)

    def test_missing_device_keeps_requested_rate(self):
        with patch("identity_capture.best_input_device", return_value=None):
            device, rate = voice_input_settings(16000)
        self.assertIsNone(device)
        self.assertEqual(rate, 16000)


class VoiceScriptTests(unittest.TestCase):
    def test_four_pages_cover_a_minute(self):
        pages = voice_pages("Ashutosh Shukla")
        self.assertEqual(len(pages), 4)
        self.assertEqual(VOICE_SECONDS, 60)
        self.assertEqual(PAGE_SECONDS, 15)
        self.assertIn("Stella", pages[0])
        self.assertIn("snow", pages[0])
        self.assertIn("cheese", pages[0])
        self.assertIn("Ashutosh", pages[1])

    def test_dots_prompt_is_the_first_page_only(self):
        pages = voice_pages("Ashutosh Shukla")
        prompt = clone_prompt_text("Ashutosh Shukla")
        self.assertEqual(prompt, pages[0])
        self.assertNotIn("Postgres", prompt)
        self.assertGreater(len(full_voice_script("Ashutosh Shukla")), len(prompt))

    def test_page_advances_every_fifteen_seconds(self):
        self.assertEqual(page_for_elapsed(0), 0)
        self.assertEqual(page_for_elapsed(14), 0)
        self.assertEqual(page_for_elapsed(15), 1)
        self.assertEqual(page_for_elapsed(45), 3)
        self.assertEqual(page_for_elapsed(90), 3)


class TrimSilenceTests(unittest.TestCase):
    def test_trim_drops_leading_and_trailing_quiet(self):
        rate = 8000
        quiet = np.zeros(rate, dtype=np.int16)
        speech = np.full(rate * 6, 3000, dtype=np.int16)
        pcm = np.concatenate([quiet, speech, quiet])
        trimmed = trim_pcm_silence(pcm, rate, floor=400)
        self.assertLess(trimmed.size, pcm.size)
        self.assertGreaterEqual(trimmed.size, rate * 5.5)


class FirstIncompleteStepTests(unittest.TestCase):
    def _touch(self, path):
        with open(path, "wb") as handle:
            handle.write(b"x")

    def _write_wav(self, path, seconds):
        with wave.open(path, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(8000)
            wav.writeframes(bytes([1, 0] * int(8000 * seconds)))

    def test_starts_at_voice_when_front_and_clip_exist(self):
        with tempfile.TemporaryDirectory() as folder:
            portrait = os.path.join(folder, "portrait.jpg")
            video = os.path.join(folder, "sitting.avi")
            voice = os.path.join(folder, "voice.wav")
            self._touch(portrait)
            self._touch(video)
            with patch("identity_capture.default_portrait_save_path", return_value=portrait):
                with patch("identity_capture.default_video_save_path", return_value=video):
                    with patch("identity_capture.default_voice_save_path", return_value=voice):
                        self.assertEqual(first_incomplete_step(), 3)

    def test_short_voice_still_needs_the_minute_take(self):
        with tempfile.TemporaryDirectory() as folder:
            portrait = os.path.join(folder, "portrait.jpg")
            video = os.path.join(folder, "sitting.avi")
            voice = os.path.join(folder, "voice.wav")
            self._touch(portrait)
            self._touch(video)
            self._write_wav(voice, 25)
            with patch("identity_capture.default_portrait_save_path", return_value=portrait):
                with patch("identity_capture.default_video_save_path", return_value=video):
                    with patch("identity_capture.default_voice_save_path", return_value=voice):
                        self.assertEqual(first_incomplete_step(), 3)

    def test_long_enough_voice_completes_enrollment(self):
        with tempfile.TemporaryDirectory() as folder:
            portrait = os.path.join(folder, "portrait.jpg")
            video = os.path.join(folder, "sitting.avi")
            voice = os.path.join(folder, "voice.wav")
            self._touch(portrait)
            self._touch(video)
            self._write_wav(voice, 45)
            with patch("identity_capture.default_portrait_save_path", return_value=portrait):
                with patch("identity_capture.default_video_save_path", return_value=video):
                    with patch("identity_capture.default_voice_save_path", return_value=voice):
                        self.assertEqual(first_incomplete_step(), 4)


class DotsSidecarTests(unittest.TestCase):
    def test_sidecar_stays_off_without_weights(self):
        with patch("tts_sidecar.dots_local_dir", return_value=None):
            self.assertIsNone(sidecar_command())

    def test_sidecar_stays_off_without_python(self):
        with patch("tts_sidecar.dots_python", return_value=None):
            with patch("tts_sidecar.dots_local_dir", return_value="models/dots-tts-mf"):
                self.assertIsNone(sidecar_command())

    def test_musetalk_sidecar_stays_off_without_weights(self):
        with patch("lipsync_sidecar.musetalk_weights_dir", return_value=None):
            self.assertIsNone(musetalk_sidecar_command())

    def test_generate_budget_leaves_room_after_clone_prompt(self):
        self.assertGreaterEqual(MAX_GENERATE_LENGTH, 256)

    def test_short_answer_uses_far_fewer_patches_than_the_ceiling(self):
        hello = generate_patch_budget("Hello, I am Ashutosh Shukla.")
        bio = generate_patch_budget(
            "Hello, I am Ashutosh Shukla, a backend developer with Kafka and FastAPI."
        )
        self.assertLess(hello, 90)
        self.assertLess(hello, bio)
        self.assertLess(bio, MAX_GENERATE_LENGTH)
