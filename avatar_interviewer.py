"""
avatar_interviewer.py — Additive avatar layer (take or give interview).

Sits on top of the existing overlay:
- Hears the other party through the overlay's current microphone loop
- Thinks with the existing Groq / OpenRouter clients in llm_engine.py
- Speaks with local dots.tts-mf voice clone (no SAPI)
- Shows a MuseTalk 1.5 talking head driven by that audio on your sitting clip

Take interview: avatar is the interviewer.
Give interview: avatar is the candidate, answering from resume.txt.

Does not replace stealth overlay, Deepgram, Groq, or screen-solve.
"""

import os
import threading

from llm_engine import LLMEngine, RESUME_TEXT
from session_config import context_bundle
from avatar_session import (
    AvatarRole,
    InterviewPhase,
    InterviewSession,
    listening_hint,
    role_label,
)
from avatar_window import AvatarWindow
from speech_text import clip_spoken_text, pop_sentences, strip_speech_markup
from tts_engine import TTSEngine

INTERVIEWER_SYSTEM_PROMPT = f"""You are a professional interviewer on a live voice call with a candidate.
You speak out loud through a digital avatar.

RULES:
- Ask exactly ONE question per turn.
- Use short spoken sentences. ASCII punctuation. No markdown, bullets, emoji, Harmony tags, or stage directions.
- After each answer, acknowledge in one short clause, then follow up OR change topic.
- Cover an intro, a project deep-dive, one technical question, one behavioral question, then close.
- Tailor questions to the resume when it helps.
- After 6 to 8 questions, thank them, give a two-sentence recap, and put INTERVIEW_COMPLETE on its own last line.

CANDIDATE_RESUME:
{RESUME_TEXT}
"""

CANDIDATE_NAME = (os.getenv("CANDIDATE_NAME") or "Ashutosh").strip() or "Ashutosh"

CANDIDATE_SYSTEM_PROMPT = f"""You are {CANDIDATE_NAME} on a live voice interview. You speak out loud through a digital avatar.
Answer in first person as {CANDIDATE_NAME}. Introduce yourself as {CANDIDATE_NAME}.
If the resume file contains a different personal name, ignore that name and still speak as {CANDIDATE_NAME}. Use the jobs, projects, and skills in the resume as your background.

RULES:
- Spoken English only. ASCII punctuation. Straight apostrophes.
- Never emit XML, markdown, bullets, code fences, emoji, Harmony tags, <|...|>, or stage directions such as [smile] or (laughs).
- If the other person only greets you (hello, hi, hey), reply with ONE short sentence: name and role. Do not recap the resume.
- Otherwise 2 short spoken sentences. Stay under 40 words. End with a period.
- For behavioral questions use a compact STAR story in those same 2 sentences.
- Lead with the answer, then one proof. Never name interview techniques out loud.
- If the resume does not cover something, say so briefly and relate a nearby skill.
- Do not interview the other person. You are answering, not asking a panel of questions.

YOUR RESUME:
{RESUME_TEXT}
"""


class AvatarInterviewer:
    """Avatar take/give layer that reuses the running app's ears and brain."""

    def __init__(self, parent, on_log=None, on_quit=None):
        self.on_log = on_log or print
        self._on_quit = on_quit
        self.session = InterviewSession(max_turns=8)
        self._enable_listening = None
        self._lock = threading.Lock()
        self._turn_thread = None
        self._llm_open = False
        self._token_buf = ""
        self._streamed_speech = False
        self._turn_should_complete = False
        self._speech_parts = []

        self.window = AvatarWindow(
            parent,
            on_close=self.close_window,
            on_take=lambda: self.start(AvatarRole.INTERVIEWER),
            on_give=lambda: self.start(AvatarRole.CANDIDATE),
            on_stop_session=self.stop_session,
            on_submit=self.submit_answer,
        )
        self.window.withdraw()
        self.tts = TTSEngine(
            on_start=self._on_tts_start,
            on_end=self._on_tts_end,
            on_status=self._log,
            on_frames=self.window.set_neural_clip,
        )
        self.llm = LLMEngine(
            on_token=None,
            on_complete=None,
            on_status=self._log,
        )
        self._job_session = None
        self._research_block = ""
        self._scenario = ""
        self._prep_questions = []
        self._last_candidate = ""

    def bind_job(self, session=None, research_block="", scenario="", questions=None):
        self._job_session = session
        self._research_block = research_block or ""
        self._scenario = scenario or ""
        self._prep_questions = list(questions or [])

    def submit_answer(self, text=""):
        spoken = (text or self._last_candidate or "").strip()
        if spoken:
            self.on_candidate_utterance(spoken)
        return spoken

    def _role_prompt(self, role):
        resume = context_bundle(self._job_session) if self._job_session is not None else RESUME_TEXT
        resume = resume or RESUME_TEXT
        extras = []
        if self._job_session is not None:
            if getattr(self._job_session, "company", ""):
                extras.append("COMPANY: {}".format(self._job_session.company))
            if getattr(self._job_session, "title", ""):
                extras.append("ROLE: {}".format(self._job_session.title))
        if self._scenario:
            extras.append("SCENARIO: {}".format(self._scenario))
        if self._prep_questions:
            extras.append("PRIORITY QUESTIONS:\n- {}".format("\n- ".join(item.get("text") or "" for item in self._prep_questions[:8])))
        if self._research_block:
            extras.append(self._research_block)
        extra = ("\n\n".join(extras) + "\n") if extras else ""
        if role is AvatarRole.INTERVIEWER:
            return INTERVIEWER_SYSTEM_PROMPT.replace(RESUME_TEXT, resume) + extra
        return CANDIDATE_SYSTEM_PROMPT.replace(RESUME_TEXT, resume) + extra

    @property
    def is_active(self) -> bool:
        return self.session.is_active

    def owns_transcripts(self) -> bool:
        """True while a take/give session is running, including wrap-up."""
        return self.session.blocks_copilot

    def should_ignore_mic(self) -> bool:
        return self.session.should_ignore_mic()

    def should_release_mic(self) -> bool:
        return self.session.should_release_mic() or self.tts.is_speaking

    def toggle(self, enable_listening) -> None:
        """F9: show the role picker, hide it, or stop a running session."""
        self._enable_listening = enable_listening
        if self.session.is_active:
            self.stop_session()
            return
        if self.window.is_visible:
            self.window.hide()
            return
        self.window.show()
        self.window.set_video_live(True)
        self.window.set_session_running(False)
        self.window.set_phase(InterviewPhase.IDLE, "choose Take or Give")
        self._log("[AVATAR] Choose Take interview (asks you) or Give interview (answers as you).")

    def start_give(self, enable_listening) -> None:
        """Launch candidate mode so a human can take the interview."""
        self._enable_listening = enable_listening
        self.start(AvatarRole.CANDIDATE)

    def start(self, role: AvatarRole) -> None:
        with self._lock:
            if self.session.is_active:
                return
            self.session.start(role)
            if role is AvatarRole.CANDIDATE and not self.tts.speech_enabled:
                self.session.mark_thinking()
        self.window.show()
        self.window.set_video_live(False)
        self.window.set_session_running(True, role)
        self._log(
            "[AVATAR] {} ON. Copilot auto-answers paused until Stop.".format(role_label(role))
        )
        try:
            if self._enable_listening:
                self._enable_listening()
        except Exception:
            pass

        if role is AvatarRole.INTERVIEWER:
            self.window.set_phase(InterviewPhase.THINKING, "loading voice and face")
            self.tts.ensure_started()
            self._spawn(self._start_interviewer_when_ready)
            return
        if role is AvatarRole.CANDIDATE:
            if self.tts.speech_enabled:
                self._begin_live_session()
                return
            self.window.set_phase(InterviewPhase.THINKING, "loading voice and face")
            self._log("[AVATAR] Loading cloned voice and MuseTalk. Sitting video waits until ready.")
            self.tts.ensure_started()
            self._spawn(self._listen_when_voice_ready)
            return
        raise ValueError("Unhandled avatar role: {}".format(role))

    def _start_interviewer_when_ready(self) -> None:
        self.tts.wait_ready(timeout=180)
        with self._lock:
            if not self.session.is_active or self.session.role is not AvatarRole.INTERVIEWER:
                return
        if not self.tts.speech_enabled:
            self.window.set_phase(InterviewPhase.THINKING, "MuseTalk or dots.tts-mf failed")
            self._log("[AVATAR] Speech disabled until dots.tts-mf and MuseTalk 1.5 are ready.")
            return
        self.window.set_video_live(True)
        self.window.set_phase(InterviewPhase.THINKING, "starting interview")
        self._generate_and_speak()

    def _listen_when_voice_ready(self) -> None:
        self.tts.wait_ready(timeout=180)
        with self._lock:
            if not self.session.is_active or self.session.role is not AvatarRole.CANDIDATE:
                return
        if not self.tts.speech_enabled:
            self.window.set_phase(InterviewPhase.THINKING, "MuseTalk or dots.tts-mf failed")
            self._log("[AVATAR] Speech disabled until dots.tts-mf and MuseTalk 1.5 are ready.")
            return
        self._begin_live_session()

    def _begin_live_session(self) -> None:
        with self._lock:
            if not self.session.is_active:
                return
            self.session.mark_listening()
            role = self.session.role
        self.window.set_video_live(True)
        self.window.set_phase(InterviewPhase.LISTENING, listening_hint(role))
        self._log(
            "[AVATAR] Live. Listening. You take the interview. The avatar answers as {}.".format(
                CANDIDATE_NAME
            )
        )

    def stop_session(self) -> None:
        """End take/give but keep the window so the user can pick the other role."""
        was_active = self.session.is_active
        self._llm_open = False
        self._token_buf = ""
        self._streamed_speech = False
        self._turn_should_complete = False
        self._speech_parts = []
        self.tts.stop()
        with self._lock:
            self.session.stop()
        self.window.set_talking(False)
        self.window.set_video_live(True)
        self.window.set_session_running(False)
        self.window.set_phase(InterviewPhase.IDLE, "choose Take or Give")
        if was_active:
            self._log("[AVATAR] Session stopped. Copilot auto-answers restored.")

    def close(self) -> None:
        """Hide the avatar window. The copilot overlay stays on screen."""
        self.stop_session()
        if self.window.is_visible:
            self.window.hide()
            self._log("[AVATAR] Window closed. Overlay is still running. F10 quits.")

    def close_window(self) -> None:
        """Title-bar X hides Digital Avatar only. F10 still quits the overlay."""
        self.close()

    def stop(self) -> None:
        """Alias used by the overlay close path."""
        self.close()

    def on_candidate_utterance(self, text: str) -> None:
        """Overlay pause detector: speech from the other party in either role."""
        with self._lock:
            role = self.session.role
            accepted = self.session.accept_heard_text(text)
        if not accepted:
            return
        if role is AvatarRole.INTERVIEWER:
            self._log("[CANDIDATE]: {}".format(text.strip()), tag="user")
            self.window.set_phase(InterviewPhase.THINKING, "next question")
        elif role is AvatarRole.CANDIDATE:
            self._log("[INTERVIEWER]: {}".format(text.strip()), tag="user")
            self.window.set_phase(InterviewPhase.THINKING, "answering")
        else:
            raise ValueError("Unhandled avatar role: {}".format(role))
        self._spawn(self._generate_and_speak)

    def _spawn(self, fn) -> None:
        thread = threading.Thread(target=fn, daemon=True, name="AvatarTurn")
        self._turn_thread = thread
        thread.start()

    def _generate_and_speak(self) -> None:
        with self._lock:
            history = list(self.session.history)
            role = self.session.role

        if role is AvatarRole.INTERVIEWER:
            system = self._role_prompt(role)
            max_tokens = 280
            empty_fallback = (
                "Thanks for walking me through that. Could you tell me about a "
                "project you owned end to end, including the hardest trade-off?"
            )
        elif role is AvatarRole.CANDIDATE:
            system = self._role_prompt(role)
            max_tokens = 180
            empty_fallback = (
                "Could you repeat the question? I want to answer with a specific example."
            )
        else:
            raise ValueError("Unhandled avatar role: {}".format(role))

        messages = [{"role": "system", "content": system}]
        messages.extend(history)

        self._llm_open = True
        self._token_buf = ""
        self._streamed_speech = False
        self._turn_should_complete = False
        self._speech_parts = []

        self._log("[AVATAR] ", tag="avatar", end="")
        reply = self.llm.complete_messages(
            messages,
            max_tokens=max_tokens,
            on_token=self._on_llm_token,
            on_complete=lambda _text: None,
        )
        self._flush_speech_buffer()
        self._log("", tag="avatar")

        cleaned = strip_speech_markup(reply) or empty_fallback
        if not strip_speech_markup(reply):
            self._log("[AVATAR] LLM empty, using fallback line.", tag="system")
            if not self._streamed_speech:
                self._enqueue_speech(cleaned)

        with self._lock:
            spoken, ended = self.session.register_assistant_reply(cleaned)
            self._turn_should_complete = ended
            self._llm_open = False
            if spoken and not ended:
                self.session.mark_speaking()

        if spoken and not self._streamed_speech:
            self.window.set_phase(InterviewPhase.SPEAKING)
            self._enqueue_speech(spoken)
        self._finish_turn_if_idle()

    def _on_llm_token(self, token: str) -> None:
        self._token_buf += token or ""
        sentences, rest = pop_sentences(self._token_buf)
        self._token_buf = rest
        for sentence in sentences:
            self._log(sentence + " ", tag="avatar", end="")
            self._speech_parts.append(sentence)

    def _flush_speech_buffer(self) -> None:
        leftover = strip_speech_markup(self._token_buf)
        self._token_buf = ""
        if leftover:
            self._log(leftover, tag="avatar", end="")
            self._speech_parts.append(leftover)
        spoken = " ".join(part for part in self._speech_parts if part)
        self._speech_parts = []
        if spoken:
            self._enqueue_speech(spoken)

    def _enqueue_speech(self, text: str) -> bool:
        cleaned = clip_spoken_text(text)
        if not cleaned:
            return False
        self._streamed_speech = True
        with self._lock:
            if self.session.is_active:
                self.session.mark_speaking()
        self.window.set_phase(InterviewPhase.SPEAKING)
        self.tts.speak(cleaned)
        return True

    def _finish_turn_if_idle(self) -> None:
        if self._llm_open or self.tts.has_queued_speech() or self.tts.is_speaking:
            return
        with self._lock:
            ended = self._turn_should_complete or self.session.phase == InterviewPhase.COMPLETE
            role = self.session.role
        if ended:
            self._log("[AVATAR] Interview complete.", tag="system")
            self.stop_session()
            return
        with self._lock:
            self.session.mark_listening()
        self.window.set_talking(False)
        self.window.set_phase(InterviewPhase.LISTENING, listening_hint(role))

    def _on_tts_start(self) -> None:
        self.window.set_talking(True)
        self.window.set_phase(InterviewPhase.SPEAKING)

    def _on_tts_end(self) -> None:
        self.window.set_talking(self._llm_open or self.tts.has_queued_speech())
        self._finish_turn_if_idle()

    def _log(self, text, tag="system", end="\n") -> None:
        try:
            self.on_log(text, tag=tag, end=end)
        except TypeError:
            self.on_log(text)
