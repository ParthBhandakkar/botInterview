"""
llm_engine.py — Ultra-fast LLM Response Engine

Primary: Groq (Llama 3 70B) — ~500 tokens/sec inference via LPU
Fallback: OpenRouter — For vision tasks and rate-limit fallback
Features: Resume-aware prompts, conversation memory, streaming output
"""

import os
import base64
import threading
from io import BytesIO
from collections import deque
from dotenv import load_dotenv

load_dotenv()

# Groq setup
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# OpenRouter setup (for vision fallback)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

# Load resume
RESUME_PATH = os.path.join(os.path.dirname(__file__), "resume.txt")
RESUME_TEXT = ""
try:
    with open(RESUME_PATH, "r", encoding="utf-8") as f:
        RESUME_TEXT = f.read().strip()
except FileNotFoundError:
    RESUME_TEXT = "No resume loaded."


def _build_system_prompt():
    """Build the resume-aware system prompt."""
    return f"""You are a stealth real-time interview copilot for a candidate. Your job is to give INSTANT, CONCISE, HIGH-QUALITY answers that the candidate can speak naturally.

RULES:
- Give DIRECT answers, no fluff. Maximum 3-4 bullet points.
- Use sentence fragments and key talking points, NOT full essays.
- Be specific with numbers, technologies, and examples from the candidate's resume.
- For behavioral questions (STAR format): give a brief Situation, Action, Result.
- For technical questions: give the core concept + 1 example.
- NEVER say "I" — frame answers as if the CANDIDATE is speaking.
- Keep total response under 80 words unless it's a coding question.
- If it's a coding question, provide clean, working code with 2 bullet explanation.

CANDIDATE'S RESUME:
{RESUME_TEXT}

Remember: You are helping this specific candidate. Reference their actual experience, projects, and skills."""


SYSTEM_PROMPT = _build_system_prompt()

SCREEN_SYSTEM_PROMPT = f"""You are a senior developer helping a candidate in a live coding interview. 

RULES:
- Output CLEAN, WORKING solution code first.
- Follow with 2-3 ultra-short bullet points explaining the approach.
- Include time/space complexity.
- Use Python unless the question specifies another language.
- Do NOT hallucinate. If unsure, say so.
- Keep explanation under 40 words outside of code.

CANDIDATE'S BACKGROUND:
{RESUME_TEXT}"""


class LLMEngine:
    """Manages LLM calls with Groq (primary) and OpenRouter (fallback)."""

    def __init__(self, on_token=None, on_complete=None, on_status=None):
        """
        Args:
            on_token: Callback(str) for each streamed token
            on_complete: Callback(str) when full response is done
            on_status: Callback(str) for status messages
        """
        self.on_token = on_token
        self.on_complete = on_complete
        self.on_status = on_status or print

        # Conversation memory (last 10 exchanges)
        self.history = deque(maxlen=20)  # 10 user + 10 assistant messages

        # Initialize clients
        self._groq_client = None
        self._openrouter_client = None
        self._init_clients()

        self._generating = False
        self._cancel = False

    def _init_clients(self):
        """Initialize API clients."""
        try:
            if GROQ_API_KEY:
                from groq import Groq
                self._groq_client = Groq(api_key=GROQ_API_KEY)
                self.on_status("[LLM] Groq client ready (Llama 3 70B)")
        except Exception as e:
            self.on_status(f"[LLM] Groq init failed: {e}")

        try:
            if OPENROUTER_API_KEY:
                import openai
                self._openrouter_client = openai.OpenAI(
                    base_url="https://openrouter.ai/api/v1",
                    api_key=OPENROUTER_API_KEY
                )
                self.on_status("[LLM] OpenRouter client ready (vision fallback)")
        except Exception as e:
            self.on_status(f"[LLM] OpenRouter init failed: {e}")

    @property
    def is_busy(self):
        return self._generating

    def answer_question(self, question, source=""):
        """Generate an answer in a background thread."""
        if self._generating:
            return

        self._generating = True
        self._cancel = False
        thread = threading.Thread(
            target=self._generate_answer, args=(question, source), daemon=True
        )
        thread.start()

    def _generate_answer(self, question, source):
        """Generate answer using Groq (primary) or OpenRouter (fallback)."""
        try:
            # Add to history
            self.history.append({"role": "user", "content": question})

            # Build messages with history
            messages = [{"role": "system", "content": SYSTEM_PROMPT}]
            messages.extend(list(self.history))

            full_response = ""

            # Try Groq first (blazing fast)
            if self._groq_client:
                try:
                    full_response = self._stream_groq(messages)
                    if full_response:
                        self.history.append({"role": "assistant", "content": full_response})
                        return
                except Exception as e:
                    self.on_status(f"[LLM] Groq failed: {e}")

            # Fallback to OpenRouter
            if self._openrouter_client:
                try:
                    full_response = self._stream_openrouter(messages)
                    if full_response:
                        self.history.append({"role": "assistant", "content": full_response})
                        return
                except Exception as e:
                    self.on_status(f"[LLM] OpenRouter failed: {e}")

            self.on_status("[LLM] All providers failed!")

        except Exception as e:
            self.on_status(f"[LLM] Error: {e}")
        finally:
            self._generating = False

    def _stream_groq(self, messages):
        """Stream response from Groq."""
        models = ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]

        for model_id in models:
            try:
                response = self._groq_client.chat.completions.create(
                    model=model_id,
                    messages=messages,
                    stream=True,
                    temperature=0.3,
                    max_tokens=500,
                )

                full_text = ""
                for chunk in response:
                    if self._cancel:
                        break
                    if chunk.choices[0].delta.content:
                        token = chunk.choices[0].delta.content
                        full_text += token
                        if self.on_token:
                            self.on_token(token)

                if self.on_complete:
                    self.on_complete(full_text)

                return full_text

            except Exception as e:
                if "429" in str(e) or "rate" in str(e).lower():
                    continue
                raise

        return ""

    def _stream_openrouter(self, messages):
        """Stream response from OpenRouter."""
        models = [
            "google/gemma-4-31b-it:free",
            "meta-llama/llama-3-8b-instruct:free",
            "mistralai/mistral-7b-instruct:free",
        ]

        for model_id in models:
            try:
                response = self._openrouter_client.chat.completions.create(
                    model=model_id,
                    messages=messages,
                    stream=True,
                )

                full_text = ""
                for chunk in response:
                    if self._cancel:
                        break
                    if chunk.choices[0].delta.content:
                        token = chunk.choices[0].delta.content
                        full_text += token
                        if self.on_token:
                            self.on_token(token)

                if self.on_complete:
                    self.on_complete(full_text)

                return full_text

            except Exception as e:
                if "429" in str(e):
                    continue
                raise

        return ""

    def solve_screen(self, screenshot_pil_image):
        """
        Solve a coding question from a screenshot.
        Uses vision-capable models via OpenRouter.
        
        Args:
            screenshot_pil_image: PIL Image of the screen
        """
        if self._generating:
            return

        self._generating = True
        thread = threading.Thread(
            target=self._solve_screen_task, args=(screenshot_pil_image,), daemon=True
        )
        thread.start()

    def _solve_screen_task(self, screenshot):
        """Process screen capture through vision LLM."""
        try:
            # Convert to base64
            buffered = BytesIO()
            screenshot.save(buffered, format="JPEG", quality=50)
            img_b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")

            # Vision models (OpenRouter)
            models = [
                "google/gemma-4-31b-it:free",
                "google/gemma-4-26b-a4b-it:free",
                "openai/gpt-4o-mini",
            ]

            if not self._openrouter_client:
                self.on_status("[LLM] No vision provider available!")
                return

            for model_id in models:
                try:
                    response = self._openrouter_client.chat.completions.create(
                        model=model_id,
                        messages=[
                            {"role": "system", "content": SCREEN_SYSTEM_PROMPT},
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": "Solve the coding question visible on my screen. Provide complete, working code."},
                                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}}
                                ]
                            }
                        ],
                        stream=True,
                    )

                    full_text = ""
                    for chunk in response:
                        if self._cancel:
                            break
                        if chunk.choices[0].delta.content:
                            token = chunk.choices[0].delta.content
                            full_text += token
                            if self.on_token:
                                self.on_token(token)

                    if self.on_complete:
                        self.on_complete(full_text)

                    return

                except Exception as e:
                    if "429" in str(e):
                        continue
                    self.on_status(f"[LLM] Vision error: {e}")
                    return

            self.on_status("[LLM] All vision models rate-limited!")

        except Exception as e:
            self.on_status(f"[LLM] Screen solve error: {e}")
        finally:
            self._generating = False

    def clear_history(self):
        """Clear conversation history and cancel any in-progress generation."""
        self._cancel = True
        self.history.clear()
