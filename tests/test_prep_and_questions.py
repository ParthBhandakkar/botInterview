"""Resume fit, question bank, and practice helpers (no network)."""

import unittest

from job_profile import JobProfile
from live_context import LIVE_TOKEN_CAP, estimate_tokens, render_live_block, resolve_coding_language, should_search_now
from practice_engine import adaptive_followup, pick_practice_questions, practice_complete, scenario_catalog
from prep_engine import extract_star_anchors, map_requirement, split_requirements
from question_bank import SCENARIOS, generate_questions, learn_from_transcript, merge_questions, seed_questions


class FitTests(unittest.TestCase):
    def test_gap_does_not_invent(self):
        mapped = map_requirement("Must have 8 years of COBOL", "Python, Groq, Deepgram, resume stories")
        self.assertEqual(mapped["fit"], "gap")
        self.assertEqual(mapped["evidence"], "")

    def test_strong_uses_resume_line(self):
        resume = "Built a Groq overlay in Python for live interviews."
        mapped = map_requirement("Experience with Python and Groq", resume)
        self.assertIn(mapped["fit"], ("strong", "partial"))
        self.assertIn("Groq", mapped["evidence"])

    def test_star_and_split(self):
        must, nice = split_requirements("- Required: Python\n- Nice to have: Rust")
        self.assertTrue(must)
        self.assertTrue(nice)
        anchors = extract_star_anchors("Led a team of 4 and shipped a 30% faster search.")
        self.assertGreaterEqual(len(anchors), 1)


class BankTests(unittest.TestCase):
    def test_eight_scenarios_and_dedupe(self):
        self.assertEqual(len(SCENARIOS), 8)
        self.assertEqual(len(scenario_catalog()), 8)
        seeded = seed_questions("Acme", "MLE")
        self.assertEqual(len(seeded), 24)
        merged = merge_questions(seeded, generate_questions(JobProfile(company="Acme", title="MLE")))
        texts = [item["text"] for item in merged]
        self.assertEqual(len(texts), len(set(texts)))

    def test_transcript_learning(self):
        bank = seed_questions("Acme", "MLE")
        learned = learn_from_transcript(
            bank,
            "Interviewer: How would you detect leakage in an ML evaluation?\n",
        )
        match = [item for item in learned if "leakage" in item["text"].lower()][0]
        self.assertGreaterEqual(match["asked_count"], 1)
        self.assertFalse(match["generated"])

    def test_priority_and_followup(self):
        prep = {"questions": seed_questions("Acme", "MLE"), "priority_ids": []}
        picked = pick_practice_questions(prep, "coding", count=6)
        self.assertEqual(len(picked), 6)
        self.assertIn("example", adaptive_followup("yes", picked[0]).lower())
        self.assertTrue(practice_complete(6, 6))


class LiveContextTests(unittest.TestCase):
    def test_token_cap_and_language(self):
        profile = JobProfile(company="Acme", title="MLE")
        research = {
            "status": "complete",
            "claims": [{"text": "Acme builds widgets", "citation_ids": ["s1"], "stage": "company"}],
        }
        block = render_live_block(profile, research, {"requirements": [{"text": "Python", "fit": "strong"}]})
        self.assertLessEqual(estimate_tokens(block), LIVE_TOKEN_CAP)
        self.assertIn("COMPANY AND ROLE CONTEXT", block)
        self.assertEqual(resolve_coding_language("write this in java", None), "Java")
        self.assertEqual(resolve_coding_language("", JobProfile(coding_language="Go")), "Go")
        self.assertFalse(should_search_now("Why do you want to work here?", research))
        self.assertTrue(should_search_now("What is the latest news this week at Acme?", research))
