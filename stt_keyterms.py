"""stt_keyterms.py — Nova-3 keyterm list from session + interview glossary."""

import re

from session_config import load_text_file

MAX_TERMS = 80
MAX_TOKENS = 480

GLOSSARY = (
    "z-score",
    "IQR",
    "ROI",
    "cointegration",
    "regime shift",
    "issue tree",
    "pivot table",
    "Kalman filter",
    "XLOOKUP",
    "SUMIFS",
    "Power BI",
    "Tableau",
    "STAR",
    "backtest",
    "churn",
    "retention",
    "quantile",
    "percentile",
    "MoE",
    "world model",
)

_STOP = frozenset(
    (
        "the", "and", "for", "with", "from", "this", "that", "your", "you",
        "are", "was", "were", "have", "has", "had", "not", "but", "our",
        "their", "will", "can", "may", "into", "about", "over", "than",
        "then", "them", "they", "what", "when", "which", "how", "who",
        "engineer", "manager", "team", "role", "company", "interview",
    )
)
_PROPER = re.compile(r"\b([A-Z][A-Za-z]{2,}(?:\s+[A-Z][A-Za-z]{2,}){0,3})\b")


def _add(seen, terms, value):
    text = " ".join((value or "").split())
    if not text or len(text) < 3:
        return
    key = text.lower()
    if key in seen or key in _STOP:
        return
    seen.add(key)
    terms.append(text)


def _proper_nouns(blob):
    found = []
    for match in _PROPER.finditer(blob or ""):
        token = match.group(1).strip()
        if token.lower() not in _STOP:
            found.append(token)
    return found


def keyterms_for_session(session=None, resume_text="", extra_terms=None):
    """Company, role, resume names, and interview jargon. Capped for Nova-3."""
    seen = set()
    terms = []
    extras = list(extra_terms or [])
    extras.extend(getattr(session, "research_terms", None) or [] if session is not None else [])
    if session is not None:
        _add(seen, terms, getattr(session, "company", "") or "")
        _add(seen, terms, getattr(session, "title", "") or "")
        resume = resume_text or load_text_file(getattr(session, "resume_path", "") or "")
        jd = getattr(session, "job_description", "") or ""
    else:
        resume = resume_text or ""
        jd = ""
    for item in extras:
        _add(seen, terms, item)
    if resume:
        first = resume.strip().splitlines()[0]
        _add(seen, terms, first.split(",")[0].split("-")[0].strip())
        for name in _proper_nouns(resume[:2500]):
            _add(seen, terms, name)
    for name in _proper_nouns(jd[:2000]):
        _add(seen, terms, name)
    for item in GLOSSARY:
        _add(seen, terms, item)
    kept = []
    tokens = 0
    for term in terms:
        cost = max(1, len(term.split()))
        if len(kept) >= MAX_TERMS or tokens + cost > MAX_TOKENS:
            break
        kept.append(term)
        tokens += cost
    return kept
