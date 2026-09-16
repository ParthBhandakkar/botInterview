"""
llm_engine.py — Ultra-fast LLM Response Engine

Primary: Groq (Llama 3 70B) — ~500 tokens/sec inference via LPU
Fallback: OpenRouter — For vision tasks and rate-limit fallback
Features: Resume-aware prompts, conversation memory, streaming output
"""

import ast
import os
import re
import base64
import threading
from io import BytesIO
from collections import deque
from dotenv import load_dotenv

try:
    from groq import Groq
except ImportError:
    Groq = None

try:
    import openai
except ImportError:
    openai = None

from answer_format import OUTPUT_CONTRACT
from interview_coach import REGULAR_GUIDE, TECHNIQUE_GUIDE, with_turn_coaching
from search_ai import needs_web_search
from live_context import resolve_coding_language
from session_config import LANGUAGES, context_bundle, split_context

load_dotenv()

# Groq setup
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# OpenRouter setup (for vision fallback)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

# Llama 3.3 70B / 3.1 8B Instant were shut down on Groq for free/dev keys (16 Aug 2026).
_DEFAULT_GROQ_CHAT_MODELS = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.6-27b",
)
_DEFAULT_OPENROUTER_CHAT_MODELS = (
    "openrouter/free",
    "meta-llama/llama-3.2-3b-instruct:free",
    "google/gemma-3-27b-it:free",
)


def parse_model_list(raw, defaults):
    """Comma-separated env override, or the given defaults."""
    parts = [item.strip() for item in (raw or "").split(",") if item.strip()]
    return parts or list(defaults)


SYSTEM_PROMPT_TOKEN_BUDGET = 3200


def estimate_tokens(text):
    """Rough token count: about 4 characters per token."""
    if isinstance(text, list):
        total = 0
        for item in text:
            if isinstance(item, dict):
                total += estimate_tokens(item.get("text") or item.get("content") or "")
            else:
                total += estimate_tokens(item)
        return total
    return max(0, (len(text or "") + 3) // 4)


def messages_token_estimate(messages):
    total = 0
    for msg in messages or ():
        total += estimate_tokens(msg.get("content") or "")
    return total


def is_prompt_too_large(exc):
    """True when Groq rejected the request for TPM / payload size."""
    text = str(exc).lower()
    return (
        "413" in text
        or "too large" in text
        or "request too large" in text
        or ("rate_limit_exceeded" in text and "requested" in text)
    )


def is_retryable_provider_error(exc):
    """True when the next model in the list should be tried."""
    text = str(exc).lower()
    markers = (
        "429",
        "rate",
        "404",
        "model_not_found",
        "does not exist",
        "no endpoints",
        "not found",
        "unavailable",
    )
    return any(marker in text for marker in markers)


def spoken_delta_text(delta):
    """Keep chat content. Ignore gpt-oss Harmony reasoning on the delta."""
    if delta is None:
        return ""
    content = getattr(delta, "content", None)
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(item.get("text") or "")
            else:
                parts.append(getattr(item, "text", None) or "")
        return "".join(parts)
    return content or ""


def groq_supports_browser_search(model_id):
    """Groq built-in browser_search is gpt-oss only."""
    return "gpt-oss" in (model_id or "")


def is_browser_search_error(exc):
    """True when the model rejected the built-in search tool."""
    text = str(exc).lower()
    markers = (
        "browser_search",
        "tool_choice",
        "unknown tool",
        "unsupported tool",
        "tools is not supported",
    )
    return any(marker in text for marker in markers)


def build_groq_chat_kwargs(
    model_id,
    messages,
    max_tokens,
    temperature=0.55,
    stream=True,
    use_browser_search=False,
):
    """Chat Completions payload for Groq, including optional server-side search."""
    kwargs = {
        "model": model_id,
        "messages": messages,
        "stream": stream,
        "temperature": temperature,
        "max_completion_tokens": max_tokens,
    }
    if "gpt-oss" in (model_id or ""):
        kwargs["reasoning_effort"] = "low"
    if use_browser_search and groq_supports_browser_search(model_id):
        kwargs["tools"] = [{"type": "browser_search"}]
        kwargs["tool_choice"] = "auto"
        kwargs["stream"] = False
    return kwargs


def extract_failed_generation(exc):
    """Pull the already-written card out of Groq tool_use_failed errors."""
    raw = str(exc or "")
    if "failed_generation" not in raw.lower():
        return ""
    dash = raw.find(" - ")
    if dash >= 0:
        blob = raw[dash + 3 :].strip()
        try:
            data = ast.literal_eval(blob)
        except (ValueError, SyntaxError):
            data = None
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict):
            text = err.get("failed_generation") or ""
            if text:
                return str(text).replace("\\n", "\n").strip()
    match = re.search(
        r"failed_generation['\"]\s*:\s*['\"](.+)",
        raw,
        re.DOTALL,
    )
    if not match:
        return ""
    text = match.group(1).rstrip("'} \n")
    return text.replace("\\n", "\n").strip()


def collect_groq_reply(response, streamed, token_cb=None, should_stop=None):
    """Turn a Groq stream or one-shot completion into spoken text."""
    stop = should_stop or (lambda: False)
    if not streamed:
        choices = getattr(response, "choices", None) or []
        if not choices:
            return "", None
        choice = choices[0]
        text = spoken_delta_text(getattr(choice, "message", None))
        if token_cb and text:
            token_cb(text)
        return text, getattr(choice, "finish_reason", None)

    full_text = ""
    finish_reason = None
    for chunk in response:
        if stop():
            break
        if not getattr(chunk, "choices", None):
            continue
        choice = chunk.choices[0]
        finish_reason = getattr(choice, "finish_reason", None) or finish_reason
        token = spoken_delta_text(getattr(choice, "delta", None))
        if token:
            full_text += token
            if token_cb:
                token_cb(token)
    return full_text, finish_reason


GROQ_CHAT_MODELS = parse_model_list(os.getenv("GROQ_MODEL", ""), _DEFAULT_GROQ_CHAT_MODELS)
OPENROUTER_CHAT_MODELS = parse_model_list(
    os.getenv("OPENROUTER_MODEL", ""),
    _DEFAULT_OPENROUTER_CHAT_MODELS,
)

# Load resume
RESUME_PATH = os.path.join(os.path.dirname(__file__), "resume.txt")
RESUME_TEXT = ""
try:
    with open(RESUME_PATH, "r", encoding="utf-8") as f:
        RESUME_TEXT = f.read().strip()
except FileNotFoundError:
    RESUME_TEXT = "No resume loaded."


def language_display_name(code):
    for item, name in LANGUAGES:
        if item == (code or "en"):
            return name
    return "English"


def build_system_prompt(session=None, compact=False, research_block=""):
    """Resume-aware (or meeting) system prompt plus the overlay card contract."""
    resume = RESUME_TEXT
    documents = ""
    company = ""
    title = ""
    jd = ""
    lang = "English"
    words = 110
    guide = TECHNIQUE_GUIDE
    interview = True
    instructions = ""
    research = research_block or ""
    if session is not None:
        resume, documents = split_context(session)
        resume = resume or RESUME_TEXT
        company = getattr(session, "company", "") or ""
        title = getattr(session, "title", "") or ""
        jd = getattr(session, "job_description", "") or ""
        lang = language_display_name(getattr(session, "language", "en"))
        words = getattr(session, "max_words", 110)
        interview = bool(getattr(session, "is_interview", True))
        instructions = (getattr(session, "instructions", "") or "").strip()
        research = research or getattr(session, "research_block", "") or ""
        if not interview:
            guide = REGULAR_GUIDE
    news = ""
    rest = research
    if "Recent news:" in research:
        rest, news = research.split("Recent news:", 1)
        news = "Recent news:" + news
    if compact:
        resume = (resume or "")[:1800]
        documents = ""
        news = ""
        rest = ""
        jd = ""
        research = ""
        instructions = instructions[:400]
    role_block = (
        "You write overlay cards the candidate reads in a live job interview."
        if interview
        else "You write overlay cards for a live meeting or regular call. Do not pretend this is a job interview unless they ask."
    )
    voice = f"""VOICE:
- First person as the candidate (I, my) when this is an interview. Contractions are good: I'm, I've, that's.
- Sound warm and present, not robotic. Let feeling show in the wording without stage directions.
- Use ... once or twice where a real person would take a breath.
- ANSWER is 2 to 5 spoken sentences, under {words} words. ASCII punctuation in ANSWER.
- KEY STEPS are short cheat-sheet lines. Never say those labels out loud.
- No markdown fences around the whole card, no emoji, no Harmony tags, no [pause] / [smile] tags.
- Write the whole card in {lang}."""

    def assemble(resume_text, docs, job, news_block, research_rest, instr):
        extras = []
        if company:
            extras.append("COMPANY: {}".format(company))
        if title:
            extras.append("ROLE: {}".format(title))
        if job:
            extras.append("JOB DESCRIPTION:\n{}".format(job))
        if research_rest:
            extras.append(research_rest.strip())
        if news_block:
            extras.append(news_block.strip())
        extra = ("\n\n".join(extras) + "\n\n") if extras else ""
        instr_block = "SESSION INSTRUCTIONS:\n{}\n\n".format(instr) if instr else ""
        ctx = "\n\n".join(part for part in (resume_text, docs) if part)
        return (
            "{role} They read ANSWER verbatim.\n\n{contract}\n\n{voice}\n\n"
            "CONTENT:\n- Answer the question. Do not dump the resume.\n"
            "- Greetings: one or two spoken sentences in ANSWER, plus one KEY STEP.\n"
            "- If context does not cover it, say so briefly and pivot.\n\n"
            "{guide}\n\n{instr}{extra}CANDIDATE CONTEXT:\n{ctx}"
        ).format(
            role=role_block,
            contract=OUTPUT_CONTRACT,
            voice=voice,
            guide=guide,
            instr=instr_block,
            extra=extra,
            ctx=ctx,
        )

    jd = jd[:4000]
    instructions = instructions[:4000]
    prompt = assemble(resume, documents, jd, news, rest, instructions)
    if compact:
        return prompt
    for _ in range(10):
        if estimate_tokens(prompt) <= SYSTEM_PROMPT_TOKEN_BUDGET:
            return prompt
        if len(documents) > 200:
            documents = documents[: max(80, int(len(documents) * 0.72))]
        elif len(news) > 80:
            news = news[: max(40, int(len(news) * 0.72))]
        elif len(jd) > 200:
            jd = jd[: max(80, int(len(jd) * 0.72))]
        elif len(rest) > 120:
            rest = rest[: max(60, int(len(rest) * 0.72))]
        elif len(instructions) > 200:
            instructions = instructions[: max(80, int(len(instructions) * 0.72))]
        elif len(resume) > 400:
            resume = resume[: max(240, int(len(resume) * 0.72))]
        else:
            break
        prompt = assemble(resume, documents, jd, news, rest, instructions)
    return prompt


def build_screen_system_prompt(session=None):
    lang = "English"
    context = RESUME_TEXT
    if session is not None:
        lang = language_display_name(getattr(session, "language", "en"))
        context = context_bundle(session) or RESUME_TEXT
    extra = ""
    if session is not None and (getattr(session, "instructions", "") or "").strip():
        extra = "SESSION INSTRUCTIONS:\n{}\n\n".format(session.instructions.strip()[:2000])
    return f"""You help a candidate in a live coding interview. The problem is on their screen.

{OUTPUT_CONTRACT}

RULES:
- ANSWER is the spoken walkthrough they will say. Write it in {lang}.
- KEY STEPS must include the approach, time and space complexity, and edge cases.
- CODE is required. Use the language visible on screen, else {resolve_coding_language('', session)}.
- Working code. Do not hallucinate APIs.

{extra}CANDIDATE CONTEXT:
{context}"""


SYSTEM_PROMPT = build_system_prompt()
SCREEN_SYSTEM_PROMPT = build_screen_system_prompt()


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
        self._call_id = 0
        self.session = None
        self.model_ids = None

    def _init_clients(self):
        """Initialize API clients."""
        try:
            if GROQ_API_KEY and Groq is not None:
                self._groq_client = Groq(api_key=GROQ_API_KEY)
                self.on_status("[LLM] Groq client ready ({})".format(GROQ_CHAT_MODELS[0]))
            elif GROQ_API_KEY:
                self.on_status("[LLM] Groq package missing.")
        except Exception as e:
            self.on_status(f"[LLM] Groq init failed: {e}")

        try:
            if OPENROUTER_API_KEY and openai is not None:
                self._openrouter_client = openai.OpenAI(
                    base_url="https://openrouter.ai/api/v1",
                    api_key=OPENROUTER_API_KEY
                )
                self.on_status("[LLM] OpenRouter client ready (vision fallback)")
            elif OPENROUTER_API_KEY:
                self.on_status("[LLM] OpenRouter package missing.")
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
            messages = [{"role": "system", "content": with_turn_coaching(SYSTEM_PROMPT, question)}]
            messages.extend(list(self.history))

            full_response = ""

            use_search = needs_web_search(question)
            if use_search:
                self.on_status("[LLM] Checking the web for this question.")

            # Try Groq first (blazing fast)
            if self._groq_client:
                try:
                    full_response = self._stream_groq(
                        messages, use_browser_search=use_search
                    )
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

    def set_session(self, session):
        """Per-call session: model order, language, and prompts."""
        self.session = session
        self.model_ids = session.groq_models() if session is not None else None

    def cancel(self):
        """Stop an in-flight completion so a late-continuation can re-answer."""
        self._cancel = True
        self._call_id += 1

    def complete_messages(
        self,
        messages,
        max_tokens=350,
        on_token=None,
        on_complete=None,
        use_browser_search=False,
        model_ids=None,
        temperature=None,
    ):
        """
        Additive chat completion for extra layers (avatar interviewer).

        Does not inject the copilot system prompt and does not write to
        copilot conversation history. Copilot answer_question() is unchanged.
        """
        self._call_id += 1
        call_id = self._call_id
        self._generating = True
        self._cancel = False
        silent_complete = on_complete if on_complete is not None else (lambda _text: None)
        try:
            ntok = messages_token_estimate(messages)
            self.on_status("[LLM] prompt ~{} tokens".format(ntok))
            if self._groq_client:
                try:
                    text = self._stream_groq(
                        messages,
                        max_tokens=max_tokens,
                        on_token=on_token,
                        on_complete=silent_complete,
                        use_browser_search=use_browser_search,
                        model_ids=model_ids,
                        temperature=temperature,
                        call_id=call_id,
                    )
                    if text and call_id == self._call_id:
                        return text
                    return ""
                except Exception as e:
                    self.on_status(f"[LLM] Groq failed: {e}")

            if self._openrouter_client and call_id == self._call_id:
                try:
                    text = self._stream_openrouter(
                        messages,
                        max_tokens=max_tokens,
                        on_token=on_token,
                        on_complete=silent_complete,
                    )
                    if text:
                        return text
                except Exception as e:
                    self.on_status(f"[LLM] OpenRouter failed: {e}")

            self.on_status("[LLM] All providers failed!")
            return ""
        finally:
            if call_id == self._call_id:
                self._generating = False

    def chat_reply(self, message, transcript_tail="", last_card_text="", system_prompt=None, on_token=None):
        """Typed Chat box: same card contract, grounded in recent call context."""
        system_prompt = system_prompt or SYSTEM_PROMPT
        user = "Typed follow-up:\n{}\n\nRecent transcript:\n{}\n\nLast card:\n{}".format(
            message or "",
            (transcript_tail or "")[:2000] or "(none)",
            (last_card_text or "")[:2000] or "(none)",
        )
        max_tokens = 420
        if self.session is not None:
            max_tokens = self.session.max_tokens
        return self.complete_messages(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
            on_token=on_token or (lambda _c: None),
            on_complete=lambda _t: None,
            use_browser_search=needs_web_search(message),
            model_ids=self.model_ids,
        )

    def complete_vision(self, screenshot, system_prompt=None, user_text=""):
        """Screenshot solve; returns full text or empty."""
        system_prompt = system_prompt or SCREEN_SYSTEM_PROMPT
        user_text = user_text or "Solve the coding question visible on my screen."
        buffered = BytesIO()
        screenshot.save(buffered, format="JPEG", quality=50)
        img_b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")
        models = list(OPENROUTER_CHAT_MODELS) + ["openai/gpt-4o-mini"]
        if not self._openrouter_client:
            self.on_status("[LLM] No vision provider available!")
            return ""
        content = [
            {"type": "text", "text": user_text},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,{}".format(img_b64)}},
        ]
        for model_id in models:
            try:
                response = self._openrouter_client.chat.completions.create(
                    model=model_id,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": content},
                    ],
                    stream=False,
                    max_tokens=1200,
                )
                text, _reason = collect_groq_reply(response, streamed=False)
                if text:
                    return text
            except Exception as exc:
                if is_retryable_provider_error(exc) or "429" in str(exc):
                    continue
                self.on_status("[LLM] Vision error: {}".format(exc))
                return ""
        self.on_status("[LLM] All vision models rate-limited!")
        return ""

    def _stream_groq(
        self,
        messages,
        max_tokens=500,
        on_token=None,
        on_complete=None,
        use_browser_search=False,
        model_ids=None,
        temperature=None,
        call_id=None,
    ):
        """Stream response from Groq. Search uses a one-shot completion."""
        token_cb = self.on_token if on_token is None else on_token
        complete_cb = self.on_complete if on_complete is None else on_complete
        if temperature is None:
            temperature = 0.4 if use_browser_search else 0.55
        models = model_ids or self.model_ids or GROQ_CHAT_MODELS
        working = list(messages)

        def stale():
            return call_id is not None and self._call_id != call_id

        for model_id in models:
            if stale():
                return ""
            compact_tried = False
            try:
                kwargs = build_groq_chat_kwargs(
                    model_id,
                    working,
                    max_tokens,
                    temperature=temperature,
                    stream=True,
                    use_browser_search=use_browser_search,
                )
                try:
                    response = self._groq_client.chat.completions.create(**kwargs)
                except Exception as first:
                    recovered = extract_failed_generation(first)
                    if recovered:
                        self.on_status("[LLM] Recovered Groq answer after a tool miss.")
                        if token_cb:
                            token_cb(recovered)
                        if complete_cb:
                            complete_cb(recovered)
                        return recovered
                    msg = str(first).lower()
                    stripped = False
                    if "reasoning" in msg:
                        kwargs.pop("include_reasoning", None)
                        kwargs.pop("reasoning_format", None)
                        kwargs.pop("reasoning_effort", None)
                        stripped = True
                    if "max_completion_tokens" in msg:
                        kwargs.pop("max_completion_tokens", None)
                        kwargs["max_tokens"] = max_tokens
                        stripped = True
                    if use_browser_search and is_browser_search_error(first):
                        kwargs.pop("tools", None)
                        kwargs.pop("tool_choice", None)
                        kwargs["stream"] = True
                        stripped = True
                        self.on_status(
                            "[LLM] Web lookup unavailable; answering from resume."
                        )
                    if not stripped:
                        raise first
                    response = self._groq_client.chat.completions.create(**kwargs)

                full_text, finish_reason = collect_groq_reply(
                    response,
                    streamed=bool(kwargs.get("stream", True)),
                    token_cb=token_cb,
                    should_stop=lambda: self._cancel or stale(),
                )

                if finish_reason == "length":
                    self.on_status("[LLM] Groq hit the token cap; answer may be short.")

                if complete_cb:
                    complete_cb(full_text)

                return full_text

            except Exception as e:
                recovered = extract_failed_generation(e)
                if recovered:
                    self.on_status("[LLM] Recovered Groq answer after a tool miss.")
                    if token_cb:
                        token_cb(recovered)
                    if complete_cb:
                        complete_cb(recovered)
                    return recovered
                if is_prompt_too_large(e) and not compact_tried:
                    compact_tried = True
                    working = []
                    for msg in messages:
                        if msg.get("role") == "system" and isinstance(msg.get("content"), str):
                            working.append({
                                "role": "system",
                                "content": build_system_prompt(
                                    self.session, compact=True, research_block=""
                                ),
                            })
                        else:
                            working.append(msg)
                    self.on_status("[LLM] Prompt too large; retrying compact.")
                    try:
                        kwargs = build_groq_chat_kwargs(
                            model_id,
                            working,
                            max_tokens,
                            temperature=temperature,
                            stream=True,
                            use_browser_search=False,
                        )
                        response = self._groq_client.chat.completions.create(**kwargs)
                        full_text, _reason = collect_groq_reply(
                            response,
                            streamed=bool(kwargs.get("stream", True)),
                            token_cb=token_cb,
                            should_stop=lambda: self._cancel or stale(),
                        )
                        if complete_cb:
                            complete_cb(full_text)
                        return full_text
                    except Exception as second:
                        self.on_status("[LLM] Compact retry failed: {}".format(second))
                        continue
                if is_retryable_provider_error(e):
                    self.on_status("[LLM] Groq {} skipped: {}".format(model_id, e))
                    continue
                raise

        return ""

    def _stream_openrouter(self, messages, max_tokens=500, on_token=None, on_complete=None):
        """Stream response from OpenRouter."""
        token_cb = self.on_token if on_token is None else on_token
        complete_cb = self.on_complete if on_complete is None else on_complete
        for model_id in OPENROUTER_CHAT_MODELS:
            try:
                response = self._openrouter_client.chat.completions.create(
                    model=model_id,
                    messages=messages,
                    stream=True,
                    max_tokens=max_tokens,
                )

                full_text = ""
                for chunk in response:
                    if self._cancel:
                        break
                    if chunk.choices[0].delta.content:
                        token = chunk.choices[0].delta.content
                        full_text += token
                        if token_cb:
                            token_cb(token)

                if complete_cb:
                    complete_cb(full_text)

                return full_text

            except Exception as e:
                if is_retryable_provider_error(e):
                    self.on_status("[LLM] OpenRouter {} skipped: {}".format(model_id, e))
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
            models = list(OPENROUTER_CHAT_MODELS) + ["openai/gpt-4o-mini"]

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
