"""Unit tests for the avatar interviewer state machine (no mic, no LLM)."""

import unittest

from avatar_session import (
    INTERVIEW_COMPLETE_TOKEN,
    AvatarRole,
    InterviewPhase,
    InterviewSession,
    START_INTERVIEW_USER_MSG,
    listening_hint,
    phase_label,
    role_label,
    strip_complete_token,
)


class PhaseLabelTests(unittest.TestCase):
    def test_every_phase_has_a_label(self):
        for phase in InterviewPhase:
            label = phase_label(phase)
            self.assertTrue(label)
            self.assertIsInstance(label, str)


class StripTokenTests(unittest.TestCase):
    def test_strips_end_token(self):
        spoken, ended = strip_complete_token(
            f"Thanks for your time.\n{INTERVIEW_COMPLETE_TOKEN}"
        )
        self.assertEqual(spoken, "Thanks for your time.")
        self.assertTrue(ended)

    def test_plain_question_does_not_end(self):
        spoken, ended = strip_complete_token("Tell me about a production incident.")
        self.assertEqual(spoken, "Tell me about a production incident.")
        self.assertFalse(ended)


class RoleLabelTests(unittest.TestCase):
    def test_every_role_has_a_label(self):
        for role in AvatarRole:
            self.assertTrue(role_label(role))
        self.assertEqual(role_label(None), "No role")

    def test_listening_hints_match_take_and_give(self):
        self.assertIn("your answer", listening_hint(AvatarRole.INTERVIEWER))
        self.assertIn("interviewer", listening_hint(AvatarRole.CANDIDATE))


class InterviewSessionTests(unittest.TestCase):
    def test_idle_copilot_does_not_ignore_mic(self):
        session = InterviewSession()
        self.assertEqual(session.phase, InterviewPhase.IDLE)
        self.assertFalse(session.should_ignore_mic())
        self.assertFalse(session.should_release_mic())
    def test_start_thinks_and_does_not_listen_yet(self):
        session = InterviewSession()
        session.start()
        self.assertEqual(session.phase, InterviewPhase.THINKING)
        self.assertTrue(session.is_active)
        self.assertTrue(session.should_ignore_mic())
        self.assertTrue(session.should_release_mic())
        self.assertEqual(session.history[0]["content"], START_INTERVIEW_USER_MSG)

    def test_rejects_answers_until_listening(self):
        session = InterviewSession()
        session.start()
        self.assertFalse(session.accept_candidate_answer("I led the Kafka pipeline."))

    def test_accepts_answer_only_while_listening(self):
        session = InterviewSession()
        session.start()
        session.mark_listening()
        self.assertTrue(session.accept_candidate_answer("I led the Kafka pipeline."))
        self.assertEqual(session.phase, InterviewPhase.THINKING)
        self.assertEqual(session.history[-1]["role"], "user")

    def test_follow_up_then_listen_again(self):
        session = InterviewSession()
        session.start()
        self.assertTrue(session.should_release_mic())
        session.mark_listening()
        self.assertFalse(session.should_release_mic())
        session.accept_candidate_answer("I used Kafka and FastAPI.")
        self.assertTrue(session.should_release_mic())
        spoken, ended = session.register_assistant_reply(
            "Nice. What was the hardest part of that system?"
        )
        self.assertTrue(session.should_release_mic())
        self.assertFalse(ended)
        self.assertEqual(session.phase, InterviewPhase.SPEAKING)
        self.assertIn("hardest part", spoken)
        session.mark_listening()
        self.assertFalse(session.should_ignore_mic())

    def test_complete_token_ends_interview(self):
        session = InterviewSession(max_turns=8)
        session.start()
        spoken, ended = session.register_assistant_reply(
            f"We will follow up this week.\n{INTERVIEW_COMPLETE_TOKEN}"
        )
        self.assertTrue(ended)
        self.assertEqual(session.phase, InterviewPhase.COMPLETE)
        self.assertIn("follow up", spoken)
        self.assertFalse(session.is_active)
        self.assertFalse(session.should_ignore_mic())

    def test_max_turns_ends_without_token(self):
        session = InterviewSession(max_turns=2)
        session.start()
        session.register_assistant_reply("Question one?")
        spoken, ended = session.register_assistant_reply("Question two?")
        self.assertTrue(ended)
        self.assertEqual(session.turn_count, 2)
        self.assertEqual(spoken, "Question two?")

    def test_candidate_starts_listening_for_interviewer(self):
        session = InterviewSession()
        session.start(AvatarRole.CANDIDATE)
        self.assertEqual(session.role, AvatarRole.CANDIDATE)
        self.assertEqual(session.phase, InterviewPhase.LISTENING)
        self.assertFalse(session.should_ignore_mic())
        self.assertEqual(session.history, [])
        self.assertTrue(session.accept_heard_text("Tell me about yourself."))
        self.assertEqual(session.phase, InterviewPhase.THINKING)

    def test_candidate_does_not_auto_end(self):
        session = InterviewSession(max_turns=2)
        session.start(AvatarRole.CANDIDATE)
        session.accept_heard_text("What was your last project?")
        spoken, ended = session.register_assistant_reply(
            "I built the Kafka pipeline at SKDIV."
        )
        self.assertFalse(ended)
        self.assertEqual(session.phase, InterviewPhase.SPEAKING)
        self.assertIn("Kafka", spoken)

    def test_stop_returns_to_idle_so_copilot_can_resume(self):
        session = InterviewSession()
        session.start()
        session.mark_listening()
        self.assertTrue(session.blocks_copilot)
        session.stop()
        self.assertEqual(session.phase, InterviewPhase.IDLE)
        self.assertFalse(session.is_active)
        self.assertFalse(session.blocks_copilot)
        self.assertFalse(session.should_ignore_mic())
        self.assertIsNone(session.role)
        self.assertEqual(session.history, [])

    def test_stop_twice_stays_idle(self):
        session = InterviewSession()
        session.start()
        session.stop()
        session.stop()
        self.assertFalse(session.is_active)
        self.assertEqual(session.phase, InterviewPhase.IDLE)

    def test_mark_thinking_releases_mic(self):
        session = InterviewSession()
        session.start(AvatarRole.CANDIDATE)
        self.assertFalse(session.should_release_mic())
        session.mark_thinking()
        self.assertTrue(session.should_release_mic())
        self.assertTrue(session.should_ignore_mic())
        session.mark_listening()
        self.assertFalse(session.should_ignore_mic())


class CandidateIdentityTests(unittest.TestCase):
    def test_give_prompt_speaks_as_configured_name(self):
        from avatar_interviewer import CANDIDATE_NAME, CANDIDATE_SYSTEM_PROMPT

        self.assertTrue(CANDIDATE_NAME)
        self.assertIn(CANDIDATE_NAME, CANDIDATE_SYSTEM_PROMPT)
        self.assertIn("first person", CANDIDATE_SYSTEM_PROMPT)
        self.assertIn("greets", CANDIDATE_SYSTEM_PROMPT)
        self.assertIn("Harmony", CANDIDATE_SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
