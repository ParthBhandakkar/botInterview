"""Unit tests for LLM model-list parsing (no network)."""

import unittest

from llm_engine import (
    RESUME_TEXT,
    SYSTEM_PROMPT,
    build_groq_chat_kwargs,
    build_system_prompt,
    collect_groq_reply,
    estimate_tokens,
    extract_failed_generation,
    is_prompt_too_large,
    is_retryable_provider_error,
    parse_model_list,
)
from session_config import SessionConfig


class ParseModelListTests(unittest.TestCase):
    def test_blank_uses_defaults(self):
        self.assertEqual(parse_model_list("", ("a", "b")), ["a", "b"])

    def test_comma_override(self):
        self.assertEqual(parse_model_list(" x ,y ", ("a",)), ["x", "y"])


class ResumeGroundingTests(unittest.TestCase):
    def test_resume_is_ashutosh_not_parth(self):
        self.assertTrue(RESUME_TEXT.startswith("Ashutosh Shukla"))
        self.assertIn("AI makes Possible", RESUME_TEXT)
        self.assertIn("ashutosh-shukla-261676250", RESUME_TEXT)
        self.assertIn("BrahmVaaky", RESUME_TEXT)
        self.assertIn("Ashutosh Shukla", SYSTEM_PROMPT)
        self.assertIn("AI makes Possible", SYSTEM_PROMPT)
        lowered = SYSTEM_PROMPT.lower()
        self.assertIn("first person", lowered)
        self.assertIn("verbatim", lowered)
        self.assertIn("contraction", lowered)
        self.assertIn("warm", lowered)
        self.assertIn("...", SYSTEM_PROMPT)
        self.assertIn("lead with the answer", lowered)
        self.assertIn("star", lowered)
        self.assertIn("never say the method names", lowered)
        self.assertIn("question:", lowered)
        self.assertIn("key steps", lowered)
        self.assertNotIn("never say i", lowered)
        self.assertNotIn("bullet points", lowered)

    def test_session_prompt_includes_company_and_language(self):
        cfg = SessionConfig(company="Acme", job_description="Train world models.", language="en")
        prompt = build_system_prompt(cfg)
        self.assertIn("Acme", prompt)
        self.assertIn("Train world models.", prompt)
        self.assertIn("English", prompt)

    def test_session_prompt_includes_instructions(self):
        cfg = SessionConfig(instructions="Use STAR stories.")
        prompt = build_system_prompt(cfg)
        self.assertIn("SESSION INSTRUCTIONS", prompt)
        self.assertIn("Use STAR stories.", prompt)

    def test_research_block_dropped_on_compact(self):
        cfg = SessionConfig(company="Acme")
        block = "COMPANY AND ROLE CONTEXT\nVerified facts:\n- Acme ships widgets\nRecent news:\n- Acme launched X"
        full = build_system_prompt(cfg, research_block=block)
        compact = build_system_prompt(cfg, compact=True, research_block=block)
        self.assertIn("Acme ships widgets", full)
        self.assertNotIn("Acme ships widgets", compact)
        self.assertNotIn("Recent news", compact)


class RetryableErrorTests(unittest.TestCase):
    def test_retired_groq_model_is_retryable(self):
        err = "Error code: 404 - {'error': {'message': 'The model `llama-3.3-70b-versatile` does not exist or you do not have access to it.', 'code': 'model_not_found'}}"
        self.assertTrue(is_retryable_provider_error(Exception(err)))

    def test_auth_error_is_not_retryable(self):
        self.assertFalse(is_retryable_provider_error(Exception("Error code: 401 invalid api key")))


class GroqChatKwargsTests(unittest.TestCase):
    def test_search_forces_browser_tool_and_disables_stream(self):
        kwargs = build_groq_chat_kwargs(
            "openai/gpt-oss-120b",
            [{"role": "user", "content": "news"}],
            320,
            use_browser_search=True,
        )
        self.assertEqual(kwargs["tools"], [{"type": "browser_search"}])
        self.assertEqual(kwargs["tool_choice"], "auto")
        self.assertFalse(kwargs["stream"])

    def test_qwen_fallback_does_not_get_browser_tool(self):
        kwargs = build_groq_chat_kwargs(
            "qwen/qwen3.6-27b",
            [{"role": "user", "content": "news"}],
            320,
            use_browser_search=True,
        )
        self.assertNotIn("tools", kwargs)
        self.assertTrue(kwargs["stream"])


class CollectGroqReplyTests(unittest.TestCase):
    def test_one_shot_uses_message_content(self):
        class Message:
            content = "I'm Ashutosh."

        class Choice:
            message = Message()
            finish_reason = "stop"

        class Response:
            choices = [Choice()]

        text, reason = collect_groq_reply(Response(), streamed=False)
        self.assertEqual(text, "I'm Ashutosh.")
        self.assertEqual(reason, "stop")


class FailedGenerationTests(unittest.TestCase):
    def test_extracts_card_from_tool_use_failed(self):
        err = (
            "Error code: 400 - {'error': {'message': 'Tool choice is required, "
            "but model did not call a tool', 'type': 'invalid_request_error', "
            "'code': 'tool_use_failed', 'failed_generation': "
            "'QUESTION: How do you tailor one deck?\\nANSWER: Lead with impact.'}}"
        )
        text = extract_failed_generation(Exception(err))
        self.assertIn("QUESTION:", text)
        self.assertIn("Lead with impact", text)


class TokenBudgetTests(unittest.TestCase):
    def test_estimate_tokens_is_roughly_chars_over_four(self):
        self.assertEqual(estimate_tokens("abcd"), 1)
        self.assertGreaterEqual(estimate_tokens("x" * 400), 100)

    def test_413_is_prompt_too_large(self):
        err = "Error code: 413 - {'error': {'message': 'Request too large', 'code': 'rate_limit_exceeded'}}"
        self.assertTrue(is_prompt_too_large(Exception(err)))
        self.assertFalse(is_prompt_too_large(Exception("Error code: 401 invalid api key")))

    def test_huge_docs_are_trimmed(self):
        cfg = SessionConfig(job_description="JD " * 8000, instructions="Do this. " * 2000)
        prompt = build_system_prompt(cfg)
        self.assertLessEqual(estimate_tokens(prompt), 3600)
        compact = build_system_prompt(cfg, compact=True)
        self.assertLess(estimate_tokens(compact), estimate_tokens(prompt) + 1)
        self.assertNotIn("JD " * 50, compact)
