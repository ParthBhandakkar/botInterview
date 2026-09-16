"""answer_format.py — Structured copilot cards the overlay can render."""

import re
from dataclasses import dataclass, field

from speech_text import speakable_overlay_answer

OUTPUT_CONTRACT = """Emit exactly this layout. Do not wrap it in markdown fences.

QUESTION: <one-line restatement of what they asked>
ANSWER: <spoken first-person paragraph the candidate reads aloud; contractions; at most two ... breaths>
KEY STEPS:
- <short cheat-sheet bullet>
- <short cheat-sheet bullet>
CODE (python):
<code only when they asked for code or a coding problem is on screen; otherwise omit this whole CODE block>
"""

_HEADING = re.compile(
    r"^(?:#{1,3}\s*)?(?:\*\*)?(question|answer|key\s*steps|code)(?:\s*\(([a-z0-9+#]+)\))?(?:\*\*)?\s*:\s*(.*)$",
    re.IGNORECASE,
)
_BULLET = re.compile(r"^[\-\*\u2022]\s+")
_FENCE = re.compile(r"^```(\w+)?\s*$")
_BOLD = re.compile(r"\*\*([^*]+)\*\*")


@dataclass
class AnswerCard:
    question: str = ""
    answer: str = ""
    key_steps: list = field(default_factory=list)
    code: str = ""
    code_lang: str = ""
    source: str = "spoken"
    raw: str = ""

    @property
    def spoken(self):
        return self.answer


class CardHistory:
    """Prev / next stack of answer cards."""

    def __init__(self):
        self.cards = []
        self.index = -1

    def __len__(self):
        return len(self.cards)

    def add(self, card):
        self.cards.append(card)
        self.index = len(self.cards) - 1
        return card

    def current(self):
        if 0 <= self.index < len(self.cards):
            return self.cards[self.index]
        return None

    def prev(self):
        if self.index > 0:
            self.index -= 1
        return self.current()

    def next(self):
        if self.index + 1 < len(self.cards):
            self.index += 1
        return self.current()

    def clear(self):
        self.cards = []
        self.index = -1

    def can_prev(self):
        return self.index > 0

    def can_next(self):
        return self.index + 1 < len(self.cards)


def parse_answer_card(text, source="spoken", fallback_question=""):
    """Turn model text into an AnswerCard. Missing headings become ANSWER."""
    raw = text or ""
    sections = _split_sections(raw)
    question = _clean_line(sections.get("question") or fallback_question)
    answer = speakable_overlay_answer(sections.get("answer") or "")
    if not answer and not sections.get("code"):
        answer = speakable_overlay_answer(raw)
    steps = _parse_steps(sections.get("key steps") or "")
    code, lang = sections.get("code", ("", ""))
    if isinstance(code, tuple):
        code, lang = code
    return AnswerCard(
        question=question,
        answer=answer,
        key_steps=steps,
        code=(code or "").strip(),
        code_lang=(lang or "").strip().lower(),
        source=source,
        raw=raw,
    )


def _split_sections(text):
    sections = {}
    current = None
    buf = []
    code_lang = ""
    in_fence = False
    for raw_line in (text or "").replace("\r\n", "\n").split("\n"):
        line = raw_line.rstrip()
        fence = _FENCE.match(line.strip())
        if fence:
            in_fence = not in_fence
            if in_fence and fence.group(1) and current == "code":
                code_lang = fence.group(1)
            continue
        if not in_fence:
            heading = _HEADING.match(_BOLD.sub(r"\1", line.strip()))
            if heading:
                _store_section(sections, current, buf, code_lang)
                current = heading.group(1).lower()
                if current.replace(" ", "") == "keysteps":
                    current = "key steps"
                code_lang = heading.group(2) or code_lang
                rest = (heading.group(3) or "").strip()
                buf = [rest] if rest else []
                continue
        buf.append(line)
    _store_section(sections, current, buf, code_lang)
    return sections


def _store_section(sections, current, buf, code_lang):
    if current is None:
        return
    body = "\n".join(buf).strip()
    if current == "code":
        sections["code"] = (body, code_lang)
    else:
        sections[current] = body


def _parse_steps(text):
    steps = []
    for line in (text or "").split("\n"):
        line = _BULLET.sub("", line.strip())
        if line:
            steps.append(line)
    return steps


def _clean_line(text):
    return _BOLD.sub(r"\1", " ".join((text or "").split())).strip()


def card_plain_text(card):
    """Clipboard / notes dump of a card."""
    lines = []
    if card.question:
        lines.append("Question: {}".format(card.question))
    if card.answer:
        lines.append("Answer: {}".format(card.answer))
    if card.key_steps:
        lines.append("Key Steps:")
        for step in card.key_steps:
            lines.append("- {}".format(step))
    if card.code:
        lang = card.code_lang or "text"
        lines.append("Code ({}):".format(lang))
        lines.append(card.code)
    return "\n".join(lines)
