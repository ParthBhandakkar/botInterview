"""Overlay environment stays torch-free and research stays local."""

import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class IsolationTests(unittest.TestCase):
    def test_overlay_requirements_exclude_gpu_sidecars(self):
        path = os.path.join(ROOT, "requirements.txt")
        with open(path, encoding="utf-8") as handle:
            text = handle.read().lower()
        self.assertNotIn("torch", text)
        self.assertNotIn("dots.tts", text)
        self.assertNotIn("musetalk", text)
        self.assertIn("google-api-python-client", text)

    def test_gitignore_keeps_auth_local(self):
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("sessions/auth/", text)
        self.assertIn("credentials.json", text)
        self.assertIn("token.json", text)
