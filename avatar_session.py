"""
avatar_session.py — Interview turn state for the avatar layer.

This is a pure state machine. It does not replace STT or LLM. The overlay
still owns the microphone; this module only decides when the avatar may
speak, listen, or ignore echo from its own TTS.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class InterviewPhase(Enum):
    IDLE = "idle"
    THINKING = "thinking"
    SPEAKING = "speaking"
    LISTENING = "listening"
    COMPLETE = "complete"


class AvatarRole(Enum):
    """Take interview = avatar is the interviewer. Give interview = avatar is the candidate."""

    INTERVIEWER = "take"
    CANDIDATE = "give"


START_INTERVIEW_USER_MSG = (
    "Start the interview now. Greet the candidate in one short sentence, "
    "then ask your first question. Speak as if you are on a live voice call."
)

INTERVIEW_COMPLETE_TOKEN = "INTERVIEW_COMPLETE"


def phase_label(phase: InterviewPhase) -> str:
    """Human-readable status for the avatar window and overlay."""
    if phase is InterviewPhase.IDLE:
        return "Idle"
    if phase is InterviewPhase.THINKING:
        return "Thinking"
    if phase is InterviewPhase.SPEAKING:
        return "Speaking"
    if phase is InterviewPhase.LISTENING:
        return "Listening"
    if phase is InterviewPhase.COMPLETE:
        return "Complete"
    raise ValueError("Unhandled interview phase: {}".format(phase))


def role_label(role: Optional[AvatarRole]) -> str:
    if role is None:
        return "No role"
    if role is AvatarRole.INTERVIEWER:
        return "Take interview"
    if role is AvatarRole.CANDIDATE:
        return "Give interview"
    raise ValueError("Unhandled avatar role: {}".format(role))


def listening_hint(role: Optional[AvatarRole]) -> str:
    if role is AvatarRole.INTERVIEWER:
        return "waiting for your answer"
    if role is AvatarRole.CANDIDATE:
        return "waiting for the interviewer question"
    if role is None:
        return "choose Take or Give"
    raise ValueError("Unhandled avatar role: {}".format(role))


def strip_complete_token(text: str) -> tuple[str, bool]:
    """Remove the end token from an LLM reply. Returns (spoken_text, ended)."""
    ended = INTERVIEW_COMPLETE_TOKEN in text
    spoken = text.replace(INTERVIEW_COMPLETE_TOKEN, "").strip()
    return spoken, ended


@dataclass
class InterviewSession:
    """Tracks one avatar session. Copilot history stays in LLMEngine."""

    max_turns: int = 8
    phase: InterviewPhase = InterviewPhase.IDLE
    role: Optional[AvatarRole] = None
    turn_count: int = 0
    history: list = field(default_factory=list)

    @property
    def is_active(self) -> bool:
        return self.phase not in (InterviewPhase.IDLE, InterviewPhase.COMPLETE)

    def should_ignore_mic(self) -> bool:
        """Drop capture only while the avatar is thinking or speaking (TTS echo).

        Overlay copilot is IDLE: it must keep hearing the interviewer. Ignore
        only during THINKING/SPEAKING so cloned playback is not transcribed.
        """
        return self.phase in (InterviewPhase.THINKING, InterviewPhase.SPEAKING)

    def should_release_mic(self) -> bool:
        """Close the headset capture so Bluetooth can play TTS on the same device."""
        return self.phase in (InterviewPhase.THINKING, InterviewPhase.SPEAKING)

    @property
    def blocks_copilot(self) -> bool:
        """Copilot auto-answers stay paused until the avatar session is fully idle."""
        return self.phase != InterviewPhase.IDLE

    def start(self, role: AvatarRole = AvatarRole.INTERVIEWER) -> None:
        self.role = role
        self.turn_count = 0
        if role is AvatarRole.INTERVIEWER:
            self.phase = InterviewPhase.THINKING
            self.history = [{"role": "user", "content": START_INTERVIEW_USER_MSG}]
            return
        if role is AvatarRole.CANDIDATE:
            # Wait for the human interviewer to ask something first.
            self.phase = InterviewPhase.LISTENING
            self.history = []
            return
        raise ValueError("Unhandled avatar role: {}".format(role))

    def accept_heard_text(self, text: str) -> bool:
        """Queue speech from the other party. False if the avatar is not listening."""
        cleaned = (text or "").strip()
        if not cleaned or self.phase != InterviewPhase.LISTENING:
            return False
        self.history.append({"role": "user", "content": cleaned})
        self.phase = InterviewPhase.THINKING
        return True

    def accept_candidate_answer(self, text: str) -> bool:
        """Back-compat alias used by older interviewer tests."""
        return self.accept_heard_text(text)

    def register_assistant_reply(self, text: str) -> tuple[str, bool]:
        """Store the avatar's spoken line. Candidate mode does not auto-end."""
        spoken, token_ended = strip_complete_token(text or "")
        if spoken:
            self.history.append({"role": "assistant", "content": spoken})
        self.turn_count += 1

        if self.role is AvatarRole.CANDIDATE:
            self.phase = InterviewPhase.SPEAKING
            return spoken, False

        if self.role is AvatarRole.INTERVIEWER or self.role is None:
            ended = token_ended or self.turn_count >= self.max_turns
            if ended:
                self.phase = InterviewPhase.COMPLETE
            else:
                self.phase = InterviewPhase.SPEAKING
            return spoken, ended

        raise ValueError("Unhandled avatar role: {}".format(self.role))

    def mark_thinking(self) -> None:
        if self.phase != InterviewPhase.COMPLETE:
            self.phase = InterviewPhase.THINKING

    def mark_speaking(self) -> None:
        if self.phase != InterviewPhase.COMPLETE:
            self.phase = InterviewPhase.SPEAKING

    def mark_listening(self) -> None:
        if self.phase != InterviewPhase.COMPLETE:
            self.phase = InterviewPhase.LISTENING

    def stop(self) -> None:
        self.phase = InterviewPhase.IDLE
        self.role = None
        self.turn_count = 0
        self.history = []
