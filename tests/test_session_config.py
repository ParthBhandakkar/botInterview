"""Session config save/load and document loading (no network)."""

import os
import tempfile
import unittest

import session_config
from session_config import (
    DEFAULT_HOTKEYS,
    SessionConfig,
    context_bundle,
    load_last_session,
    load_text_file,
    save_last_session,
)


class SessionConfigTests(unittest.TestCase):
    def test_groq_models_put_preferred_first(self):
        cfg = SessionConfig(model="openai/gpt-oss-20b")
        models = cfg.groq_models()
        self.assertEqual(models[0], "openai/gpt-oss-20b")
        self.assertIn("openai/gpt-oss-120b", models)

    def test_hotkey_defaults_include_answer_and_auto(self):
        self.assertEqual(DEFAULT_HOTKEYS["answer"], "f2")
        self.assertEqual(DEFAULT_HOTKEYS["auto"], "f6")
        self.assertEqual(DEFAULT_HOTKEYS["move_left"], "ctrl+shift+left")
        self.assertEqual(DEFAULT_HOTKEYS["self_listen"], "ctrl+alt+m")
        self.assertEqual(DEFAULT_HOTKEYS["panic"], "ctrl+shift+h")

    def test_language_list_covers_parakeet_set(self):
        codes = {code for code, _name in session_config.LANGUAGES}
        self.assertIn("en", codes)
        self.assertIn("hi", codes)
        self.assertGreaterEqual(len(codes), 30)

    def test_save_and_load_roundtrip(self):
        original = session_config.LAST_SESSION_PATH
        original_dir = session_config.SESSIONS_DIR
        try:
            with tempfile.TemporaryDirectory() as tmp:
                session_config.SESSIONS_DIR = tmp
                session_config.LAST_SESSION_PATH = os.path.join(tmp, "last_session.json")
                cfg = SessionConfig(
                    company="Acme",
                    title="ML Engineer",
                    auto_answer=False,
                    instructions="Be more technical.",
                    save_transcript=False,
                )
                save_last_session(cfg)
                loaded = load_last_session()
                self.assertEqual(loaded.company, "Acme")
                self.assertEqual(loaded.title, "ML Engineer")
                self.assertFalse(loaded.auto_answer)
                self.assertEqual(loaded.instructions, "Be more technical.")
                self.assertFalse(loaded.save_transcript)
        finally:
            session_config.SESSIONS_DIR = original_dir
            session_config.LAST_SESSION_PATH = original

    def test_migrates_teams_mute_hotkey(self):
        original = session_config.LAST_SESSION_PATH
        original_dir = session_config.SESSIONS_DIR
        try:
            with tempfile.TemporaryDirectory() as tmp:
                session_config.SESSIONS_DIR = tmp
                session_config.LAST_SESSION_PATH = os.path.join(tmp, "last_session.json")
                cfg = SessionConfig(hotkeys={"self_listen": "ctrl+shift+m"})
                save_last_session(cfg)
                loaded = load_last_session()
                self.assertEqual(loaded.hotkeys["self_listen"], "ctrl+alt+m")
                self.assertEqual(loaded.hotkeys["panic"], "ctrl+shift+h")
        finally:
            session_config.SESSIONS_DIR = original_dir
            session_config.LAST_SESSION_PATH = original

    def test_load_text_file_txt_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "note.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("hello docs")
            self.assertEqual(load_text_file(path), "hello docs")
            self.assertEqual(load_text_file(os.path.join(tmp, "nope.txt")), "")

    def test_context_bundle_interview_includes_resume(self):
        cfg = SessionConfig(mode="interview")
        text = context_bundle(cfg)
        self.assertTrue(len(text) > 20)

    def test_legacy_json_gets_lifecycle_defaults(self):
        original = session_config.LAST_SESSION_PATH
        original_dir = session_config.SESSIONS_DIR
        try:
            with tempfile.TemporaryDirectory() as tmp:
                session_config.SESSIONS_DIR = tmp
                session_config.LAST_SESSION_PATH = os.path.join(tmp, "last_session.json")
                with open(session_config.LAST_SESSION_PATH, "w", encoding="utf-8") as handle:
                    handle.write('{"company": "Acme", "title": "MLE"}')
                loaded = load_last_session()
                self.assertEqual(loaded.company, "Acme")
                self.assertEqual(loaded.profile_id, "")
                self.assertEqual(loaded.job_url, "")
                self.assertEqual(loaded.coding_language, "")
                self.assertFalse(loaded.auto_screen_context)
                self.assertEqual(loaded.screen_target, "foreground")
                self.assertEqual(loaded.practice_defaults, {})
        finally:
            session_config.SESSIONS_DIR = original_dir
            session_config.LAST_SESSION_PATH = original
