"""JobProfile schema, ids, and compact snapshots (no network)."""

import unittest

from job_profile import (
    Claim,
    JobProfile,
    claim_from_dict,
    compact_profile,
    make_profile_id,
    profile_from_dict,
    profile_from_session,
    profile_to_dict,
)
from session_config import SessionConfig


class ProfileIdTests(unittest.TestCase):
    def test_stable_for_same_company_role_url(self):
        first = make_profile_id("Acme", "MLE", "https://jobs.example.com/a")
        second = make_profile_id("acme", "MLE", "https://jobs.example.com/a")
        self.assertEqual(first, second)
        other = make_profile_id("Acme", "MLE", "https://jobs.example.com/b")
        self.assertNotEqual(first, other)


class ProfileSchemaTests(unittest.TestCase):
    def test_roundtrip_and_corrupt_json(self):
        profile = JobProfile(company="Acme", title="Analyst", job_url="https://x.example/job")
        profile.ensure_ids()
        payload = profile_to_dict(profile)
        loaded = profile_from_dict(payload)
        self.assertEqual(loaded.company, "Acme")
        self.assertEqual(loaded.profile_id, profile.profile_id)
        empty = profile_from_dict("not-a-dict")
        self.assertEqual(empty.company, "")
        partial = profile_from_dict({"company": "Nova", "bogus": 1})
        self.assertEqual(partial.company, "Nova")
        self.assertTrue(partial.profile_id)

    def test_compact_drops_session_summaries(self):
        profile = JobProfile(company="Acme", session_summaries=[{"date": "2026-09-16"}])
        compact = compact_profile(profile)
        self.assertNotIn("session_summaries", compact)
        self.assertEqual(compact["company"], "Acme")

    def test_claim_confidence_defaults(self):
        claim = claim_from_dict({"text": "Ships models", "confidence": "nope"})
        self.assertEqual(claim.confidence, "unknown")
        self.assertIsInstance(Claim(text="x"), Claim)

    def test_from_session_copies_lifecycle_fields(self):
        cfg = SessionConfig(
            company="Acme",
            title="MLE",
            job_url="https://jobs.example.com/x",
            coding_language="Go",
            auto_screen_context=True,
            screen_target="monitor",
        )
        profile = profile_from_session(cfg)
        self.assertEqual(profile.coding_language, "Go")
        self.assertTrue(profile.auto_screen_context)
        self.assertEqual(profile.screen_target, "monitor")
        self.assertEqual(profile.job_url, cfg.job_url)
