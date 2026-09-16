"""question_gate.py — Auto-answer only after the interviewer finishes a paragraph."""

import re
import time

HOLD_QUESTION_S = 2.2
HOLD_STATEMENT_S = 3.5
HOLD_INCOMPLETE_S = 6.0
FALLBACK_S = 7.0
LATE_CONTINUE_S = 5.0

_STARTERS = (
    "what",
    "why",
    "how",
    "who",
    "where",
    "when",
    "which",
    "tell",
    "describe",
    "explain",
    "walk",
    "give",
    "share",
    "talk",
    "name",
    "list",
    "compare",
    "discuss",
    "estimate",
    "imagine",
    "suppose",
    "assume",
    "rank",
    "prioritize",
    "summarize",
    "outline",
    "define",
    "suggest",
    "recommend",
    "propose",
    "let's",
    "i'd like",
    "your thoughts",
    "can you",
    "could you",
    "do you",
    "did you",
    "have you",
    "are you",
    "implement",
    "write",
    "design",
    "reverse",
    "solve",
)
_HANGING = frozenset(
    (
        "how", "what", "why", "who", "when", "where", "which", "the", "a", "an",
        "to", "me", "and", "or", "of", "for", "with", "from", "into", "about",
        "plus", "then", "so", "that", "example", "including", "without",
    )
)
_SHORT_OK = (
    "who are you",
    "what's your name",
    "what is your name",
    "any questions",
)
_ACK_LINE = re.compile(
    r"^(thanks?|thank you|got it|i see|good|no problem|take your time|"
    r"switching gears|that'?s (helpful|clear|strong|solid|smart|a \w+)|"
    r"i (like|appreciate) that|hi\b|hello\b|my name is|"
    r"i'?m an? (ai )?recruiter|it was a pleasure|you'?re welcome|"
    r"exactly|makes sense|please say save)\b",
    re.IGNORECASE,
)
_WORD = re.compile(r"[A-Za-z0-9']+")
_SPACE = re.compile(r"\s+")


def normalize_text(text):
    return _SPACE.sub(" ", (text or "").strip())


def word_count(text):
    return len(_WORD.findall(text or ""))


def _strip_leadins(lowered):
    body = (lowered or "").strip()
    for prefix in ("okay. ", "ok. ", "alright. ", "so "):
        if body.startswith(prefix):
            body = body[len(prefix):].strip()
    return body


def _starts_like_question(lowered):
    body = _strip_leadins(lowered)
    padded = " {} ".format(body)
    return any(body.startswith(start) or " {} ".format(start) in padded for start in _STARTERS)


def has_ask(text):
    """True when the utterance actually asks the candidate something."""
    cleaned = normalize_text(text)
    if not cleaned:
        return False
    if "?" in cleaned and word_count(cleaned) >= 3:
        return True
    return _starts_like_question(cleaned.lower())


def looks_like_ack(text):
    """True for thanks / feedback / protocol with no question in it."""
    cleaned = normalize_text(text)
    if not cleaned or has_ask(cleaned):
        return False
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    bits = [item.strip() for item in sentences if item.strip()]
    if not bits:
        return False
    return all(_ACK_LINE.search(item) or word_count(item) <= 4 for item in bits)


def looks_incomplete(text):
    """True when the interviewer is mid-sentence or mid-list."""
    cleaned = normalize_text(text)
    if not cleaned:
        return True
    lowered = cleaned.lower().rstrip()
    if lowered.endswith(","):
        return True
    if any(lowered.endswith(tail) for tail in ("for example", "such as", "as well as")):
        return True
    if cleaned.endswith("?"):
        last = re.split(r"[.!]+\s+", cleaned)[-1].strip()
        last_l = last.lower().rstrip("?").strip()
        if last_l in _SHORT_OK or any(last_l.startswith(item) for item in _SHORT_OK):
            return False
        return word_count(last) <= 2
    words = _WORD.findall(lowered)
    last_word = words[-1] if words else ""
    return last_word in _HANGING


def looks_complete(text):
    """True when the utterance is a finished question, not a fragment or thanks."""
    cleaned = normalize_text(text)
    if not cleaned or looks_like_ack(cleaned) or looks_incomplete(cleaned):
        return False
    lowered = cleaned.lower()
    words = word_count(cleaned)
    if lowered in _SHORT_OK or any(lowered.startswith(item) for item in _SHORT_OK):
        return words >= 3
    ends_q = cleaned.endswith("?")
    ends_stop = cleaned.endswith(".") or cleaned.endswith("!")
    if ends_q and words < 3:
        return False
    if ends_q and words >= 3:
        return True
    started = _starts_like_question(lowered)
    if started and ends_stop and words >= 5:
        return True
    if started and words >= 10:
        return True
    return False


def is_near_duplicate(left, right):
    a = normalize_text(left).lower().rstrip("?.!")
    b = normalize_text(right).lower().rstrip("?.!")
    if not a or not b:
        return False
    if a == b:
        return True
    return a in b or b in a


def hold_needed(text, statement_s=HOLD_STATEMENT_S):
    """Silence required after the last speech before Auto Answer fires."""
    if looks_incomplete(text):
        return HOLD_INCOMPLETE_S
    if looks_complete(text) and normalize_text(text).endswith("?"):
        return HOLD_QUESTION_S
    if looks_complete(text):
        return statement_s
    return statement_s


class QuestionGate:
    """Hold Deepgram finals until the interviewer stays quiet, then fire the full paragraph."""

    def __init__(
        self,
        merge_s=6.0,
        hold_s=HOLD_STATEMENT_S,
        recent_s=90.0,
        extend_s=FALLBACK_S,
        late_s=LATE_CONTINUE_S,
    ):
        self.merge_s = merge_s
        self.hold_s = hold_s
        self.recent_s = recent_s
        self.extend_s = extend_s
        self.late_s = late_s
        self._recent = []
        self._last_final_at = 0.0
        self._last_speech_at = 0.0
        self._last_fired = ""
        self._fired_at = 0.0
        self._answered_at = 0.0

    def note_speech(self, now=None):
        """Interim audio: she is still talking, so do not start the hold clock yet."""
        self._last_speech_at = time.time() if now is None else now

    def on_final(self, text, now=None):
        """Store a transcript slice. Auto Answer only happens in flush() after silence."""
        now = time.time() if now is None else now
        cleaned = normalize_text(text)
        if not cleaned:
            return None
        self._recent.append((now, cleaned))
        self._last_final_at = now
        self._trim_recent(now)
        if self._fired_at and (now - self._fired_at) <= self.late_s and not looks_like_ack(cleaned):
            if is_near_duplicate(cleaned, self._last_fired):
                return None
            merged = normalize_text(self._last_fired + " " + cleaned)
            return self._fire(merged, force=True, now=now)
        return None

    def flush(self, now=None):
        """After adaptive silence, answer the full paragraph since the last card."""
        now = time.time() if now is None else now
        origin = max(self._last_speech_at, self._last_final_at)
        if not origin:
            return None
        waited = now - origin
        paragraph = self.recent_window(now)
        if word_count(paragraph) < 3:
            return None
        if looks_like_ack(paragraph):
            self._consume(now)
            return None
        needed = hold_needed(paragraph, statement_s=self.hold_s)
        if looks_incomplete(paragraph) and waited < HOLD_INCOMPLETE_S:
            return None
        if looks_complete(paragraph):
            if waited < needed:
                return None
            return self._fire(paragraph, now=now)
        if waited >= self.extend_s and word_count(paragraph) >= 12:
            return self._fire(paragraph, now=now)
        if waited >= self.extend_s:
            self._consume(now)
        return None

    def hold_status(self, now=None):
        """Strip copy while a paragraph is held, or None when idle."""
        now = time.time() if now is None else now
        origin = max(self._last_speech_at, self._last_final_at)
        if not origin:
            return None
        paragraph = self.recent_window(now)
        if word_count(paragraph) < 3 or looks_like_ack(paragraph):
            return None
        waited = now - origin
        return "Waiting for the interviewer to finish... {:.1f}s".format(waited)

    def recent_window(self, now=None):
        """Text since the last answer, capped at recent_s, for Auto Answer and F2."""
        now = time.time() if now is None else now
        self._trim_recent(now)
        start = max(self._answered_at, now - self.recent_s)
        parts = [text for ts, text in self._recent if ts >= start]
        return normalize_text(" ".join(parts))

    def mark_answered(self, text, now=None):
        now = time.time() if now is None else now
        self._answered_at = now
        self._last_fired = normalize_text(text)
        self._fired_at = now
        self._last_final_at = 0.0

    def _consume(self, now):
        """Drop acks / protocol so they are not glued onto the next question."""
        self._answered_at = now
        self._last_final_at = 0.0
        self._last_speech_at = 0.0

    def _fire(self, text, force=False, now=None):
        if not force and is_near_duplicate(text, self._last_fired):
            return None
        self._last_fired = text
        self._fired_at = time.time() if now is None else now
        return text

    def _trim_recent(self, now):
        floor = now - self.recent_s
        self._recent = [(ts, text) for ts, text in self._recent if ts >= floor]
