"""
speech_text.py — Spoken-text cleanup for TTS.

LLMs (especially gpt-oss) inject Harmony tags, markdown, and stage directions.
dots.tts will read those aloud if they reach the sidecar.
"""

import re
import unicodedata

_TAG = re.compile(r"<\|[^|>]*\|>")
_XML = re.compile(r"</?[A-Za-z][^>]*>")
_BRACKET = re.compile(r"\[[^\]]{1,40}\]")
_STARS = re.compile(r"\*{1,2}([^*]{1,80})\*{1,2}")
_STAGE = re.compile(
    r"\([^)]*(?:laugh|sigh|smile|grin|pause|beat|nod|wave|cough|breath)[^)]*\)",
    re.IGNORECASE,
)
_EMOJI = re.compile(
    "["
    "\U0001F300-\U0001F6FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u27BF"
    "]+",
    flags=re.UNICODE,
)
_SPACES = re.compile(r"\s+")
_SENTENCE_END = re.compile(r"(.+?[.!?])(\s+|$)")
_DASHES = {
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": " - ",
    "\u2015": "-",
    "\u2212": "-",
    "\u2043": "-",
    "\uFE58": "-",
    "\uFE63": "-",
    "\uFF0D": "-",
    "\u00A0": " ",
    "\u202F": " ",
    "\u200B": "",
    "\u200C": "",
    "\u200D": "",
    "\uFEFF": "",
    "\u00AD": "",
}


def strip_speech_markup(text):
    """Keep only words a TTS engine should speak."""
    cleaned = "".join(
        ch for ch in (text or "") if unicodedata.category(ch) != "Cs"
    )
    cleaned = unicodedata.normalize("NFKC", cleaned)
    for src, dst in _DASHES.items():
        cleaned = cleaned.replace(src, dst)
    cleaned = (
        cleaned.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    cleaned = _TAG.sub(" ", cleaned)
    cleaned = _XML.sub(" ", cleaned)
    cleaned = _BRACKET.sub(" ", cleaned)
    cleaned = _STARS.sub(r"\1", cleaned)
    cleaned = _STAGE.sub(" ", cleaned)
    cleaned = _EMOJI.sub(" ", cleaned)
    cleaned = cleaned.replace("*", " ").replace("#", " ").replace("`", " ")
    cleaned = _drop_harmony_analysis(cleaned)
    cleaned = cleaned.encode("utf-8", errors="replace").decode("utf-8")
    cleaned = cleaned.replace("\ufffd", " ")
    return _SPACES.sub(" ", cleaned).strip()


def _drop_harmony_analysis(text):
    """gpt-oss may leave 'analysis ... final' after <|channel|> tags are stripped."""
    lowered = text.lower()
    analysis_at = lowered.find("analysis")
    final_at = lowered.rfind(" final")
    if analysis_at < 0 or final_at <= analysis_at:
        return text
    return text[final_at + len(" final") :]


_BULLET_PREFIX = re.compile(r"^[\-\*\u2022]+\s*")
_ELLIPSIS = re.compile(r"\.{3,}")


def speakable_overlay_answer(text, max_words=110):
    """Turn a model dump into one paragraph the candidate can read aloud."""
    parts = []
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        line = _BULLET_PREFIX.sub("", line.strip())
        if line:
            parts.append(line)
    cleaned = clip_spoken_text(" ".join(parts), max_words=max_words)
    cleaned = _ELLIPSIS.sub(" ... ", cleaned)
    return _SPACES.sub(" ", cleaned).strip()


def clip_spoken_text(text, max_words=60):
    cleaned = strip_speech_markup(text)
    words = cleaned.split()
    if len(words) <= max_words:
        return cleaned
    clipped = " ".join(words[:max_words])
    period = clipped.rfind(".")
    if period >= 12:
        clipped = clipped[: period + 1]
    return clipped.strip()


def pop_sentences(buffer):
    """Split complete spoken sentences off a streaming buffer. Returns (ready, rest)."""
    text = buffer or ""
    ready = []
    while True:
        match = _SENTENCE_END.match(text)
        if not match:
            break
        sentence = strip_speech_markup(match.group(1))
        text = text[match.end() :]
        if sentence:
            ready.append(sentence)
    return ready, text
