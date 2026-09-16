"""answer_context.py — Spoken-answer messages plus read-time helpers."""

import re

WPM = 150
RECENT_CHARS = 800
LAST_CARD_CHARS = 600
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def last_interviewer_lines(text, limit=3, max_chars=RECENT_CHARS):
    """Keep the last few interviewer sentences so follow-ups resolve pronouns."""
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return ""
    chunks = [item.strip() for item in _SENTENCE.split(cleaned) if item.strip()]
    picked = chunks[-limit:] if chunks else [cleaned]
    joined = " ".join(picked)
    if len(joined) > max_chars:
        return joined[-max_chars:]
    return joined


def read_seconds(text):
    """Spoken length at about 150 words per minute."""
    words = len((text or "").split())
    if words <= 0:
        return 0
    return max(1, int(round(words * 60.0 / WPM)))


def read_label(text):
    return "~{}s read".format(read_seconds(text))


def build_spoken_messages(system_prompt, question, transcript_tail="", last_card_text=""):
    """System + user payload for Auto Answer / F2. Answer only the latest ask."""
    recent = last_interviewer_lines(transcript_tail) or "(none)"
    last = (last_card_text or "").strip()[:LAST_CARD_CHARS] or "(none)"
    user = (
        "Latest question (answer only this; do not repeat earlier cards):\n{}\n\n"
        "Recent interviewer (for pronouns and follow-ups):\n{}\n\n"
        "Last card:\n{}"
    ).format(question or "", recent, last)
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user},
    ]
