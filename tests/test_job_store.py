"""Atomic job workspace store and session-folder listing (no network)."""

import json
import os
import tempfile
import unittest

from job_profile import JobProfile
from job_store import (
    freeze_session_snapshot,
    list_profiles,
    list_session_dirs,
    load_json,
    load_profile,
    load_session_snapshot,
    migrate_legacy_config,
    save_posting,
    save_profile,
)
from session_config import SessionConfig


class JobStoreTests(unittest.TestCase):
    def test_atomic_roundtrip_and_corrupt_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = JobProfile(company="Acme", title="MLE")
            save_profile(profile, base=tmp)
            loaded = load_profile(profile.profile_id, base=tmp)
            self.assertEqual(loaded.company, "Acme")
            path = os.path.join(tmp, "jobs", profile.profile_id, "profile.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{not json")
            self.assertIsNone(load_profile(profile.profile_id, base=tmp))
            self.assertIsNone(load_json(path))

    def test_list_skips_archived_and_reserved_session_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = JobProfile(company="Acme", title="Live")
            archived = JobProfile(company="Old", title="Gone")
            save_profile(live, base=tmp)
            save_profile(archived, base=tmp)
            archived.archived = True
            save_profile(archived, base=tmp)
            ids = {item.profile_id for item in list_profiles(base=tmp)}
            self.assertIn(live.profile_id, ids)
            self.assertNotIn(archived.profile_id, ids)
            os.makedirs(os.path.join(tmp, "jobs"), exist_ok=True)
            os.makedirs(os.path.join(tmp, "auth"), exist_ok=True)
            os.makedirs(os.path.join(tmp, "20260916-0100-acme"))
            with open(os.path.join(tmp, "last_session.json"), "w", encoding="utf-8") as handle:
                handle.write("{}")
            dirs = list_session_dirs(base=tmp)
            names = [os.path.basename(path) for path in dirs]
            self.assertIn("20260916-0100-acme", names)
            self.assertNotIn("jobs", names)
            self.assertNotIn("auth", names)

    def test_freeze_snapshot_is_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = JobProfile(company="Acme", title="MLE", session_summaries=[{"n": 1}])
            save_profile(profile, base=tmp)
            session_dir = os.path.join(tmp, "20260916-acme")
            freeze_session_snapshot(session_dir, profile)
            profile.company = "Changed"
            save_profile(profile, base=tmp)
            frozen = load_session_snapshot(session_dir)
            self.assertEqual(frozen.company, "Acme")
            self.assertFalse(getattr(frozen, "session_summaries", []) or frozen.session_summaries)

    def test_legacy_session_creates_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = SessionConfig(company="Nova", title="Engineer", job_description="Build things.")
            profile = migrate_legacy_config(cfg, base=tmp)
            self.assertIsNotNone(profile)
            self.assertEqual(cfg.profile_id, profile.profile_id)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "jobs", profile.profile_id, "posting.txt")))
            again = migrate_legacy_config(cfg, base=tmp)
            self.assertEqual(again.profile_id, profile.profile_id)

    def test_posting_is_capped(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = JobProfile(company="Acme", title="MLE")
            save_profile(profile, base=tmp)
            body = save_posting(profile.profile_id, "x" * 70000, base=tmp)
            self.assertEqual(len(body), 60000)
