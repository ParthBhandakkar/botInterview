"""Tests for Deepgram keyterm lists (no network)."""

import unittest

from session_config import SessionConfig
from stt_keyterms import GLOSSARY, keyterms_for_session


class KeytermTests(unittest.TestCase):
    def test_includes_company_title_and_glossary(self):
        cfg = SessionConfig(company="MicroOne", title="Analyst")
        terms = keyterms_for_session(cfg, resume_text="Ashutosh Shukla\nAI makes Possible")
        lowered = [item.lower() for item in terms]
        self.assertIn("microone", lowered)
        self.assertIn("analyst", lowered)
        self.assertIn("ashutosh shukla", lowered)
        self.assertIn("iqr", lowered)
        self.assertTrue(any(item.lower() == "issue tree" for item in terms))
        self.assertLessEqual(len(terms), 80)
        self.assertIn("IQR", GLOSSARY)

    def test_caps_terms(self):
        blob = " ".join("Token{}".format(i) for i in range(200))
        terms = keyterms_for_session(SessionConfig(), resume_text=blob)
        self.assertLessEqual(len(terms), 80)

    def test_deepgram_url_encodes_keyterms(self):
        from transcriber import DeepgramTranscriber

        url = DeepgramTranscriber(keyterms=["issue tree", "IQR"])._get_ws_url()
        self.assertIn("keyterm=issue%20tree", url)
        self.assertIn("keyterm=IQR", url)
        self.assertIn("utterance_end_ms=1500", url)
