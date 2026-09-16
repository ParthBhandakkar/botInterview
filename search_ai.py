"""search_ai.py — Decide when overlay answers need a live web lookup."""

from interview_coach import kind_is_resume_story, kind_needs_web_search, question_kind

_NO_SEARCH_KINDS = frozenset(("case", "tooling"))

_WEB = (
    "latest",
    "currently",
    "current",
    "recent",
    "this week",
    "this year",
    "2025",
    "2026",
    "news",
    "headquarters",
    "current ceo",
    "who is the ceo",
    "who is our ceo",
    "founded",
    "acquire",
    "stock",
    "market cap",
    "what does",
    "who is the",
    "how many employees",
    "competitors",
    "funding",
    "valuation",
    "this company",
    "our company",
    "our product",
    "work here",
    "what do you know about",
)


def needs_web_search(question):
    """True for current facts, company-fit, pay, or a closing question."""
    text = (question or "").strip()
    if len(text) < 8:
        return False
    kind = question_kind(text)
    if kind_needs_web_search(kind):
        return True
    if kind in _NO_SEARCH_KINDS or kind_is_resume_story(kind):
        return False
    lowered = text.lower()
    return any(part in lowered for part in _WEB)
