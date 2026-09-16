"""live_context.py — Compact COMPANY AND ROLE CONTEXT and language/search helpers."""

from interview_coach import question_kind
from search_ai import needs_web_search

LIVE_TOKEN_CAP = 600
_BREAKING = (
    "latest",
    "this week",
    "breaking",
    "today",
    "announced",
    "current ceo",
    "just shipped",
)
_LANG_HINTS = (
    ("typescript", "TypeScript"),
    ("javascript", "JavaScript"),
    ("python", "Python"),
    ("golang", "Go"),
    (" golang", "Go"),
    (" in go", "Go"),
    ("java", "Java"),
    ("kotlin", "Kotlin"),
    ("c++", "C++"),
    ("c#", "C#"),
    ("csharp", "C#"),
    ("rust", "Rust"),
    ("swift", "Swift"),
    ("ruby", "Ruby"),
    ("php", "PHP"),
    ("sql", "SQL"),
)


def estimate_tokens(text):
    return max(0, (len(text or "") + 3) // 4)


def _trim(text, cap):
    body = text or ""
    while estimate_tokens(body) > cap and len(body) > 40:
        body = body[: int(len(body) * 0.85)].rsplit("\n", 1)[0]
    return body


def research_parts(research):
    news = []
    rest = []
    for claim in (research or {}).get("claims") or ():
        if not claim.get("citation_ids") and not claim.get("inferred"):
            continue
        line = "- {}".format((claim.get("text") or "").strip())
        if not line.strip("- "):
            continue
        if claim.get("inferred"):
            line += " (inferred)"
        if claim.get("stage") == "news":
            news.append(line)
        else:
            rest.append(line)
    return "\n".join(rest[:12]), "\n".join(news[:6])


def render_live_block(profile, research=None, prep=None):
    """Compact COMPANY AND ROLE CONTEXT. About 600 tokens."""
    lines = ["COMPANY AND ROLE CONTEXT"]
    if profile is not None:
        if getattr(profile, "company", ""):
            lines.append("Company: {}".format(profile.company))
        if getattr(profile, "title", ""):
            lines.append("Role: {}".format(profile.title))
    mapped = list((prep or {}).get("requirements") or [])
    if mapped:
        lines.append("Top requirements:")
        for item in mapped[:8]:
            lines.append("- {} [{}]".format(item.get("text", "")[:120], item.get("fit") or "gap"))
    rest, news = research_parts(research)
    if rest:
        lines.append("Verified facts:")
        lines.append(rest)
    if news:
        lines.append("Recent news:")
        lines.append(news)
    stories = list((prep or {}).get("stories") or [])
    if stories:
        lines.append("Story anchors:")
        for story in stories[:4]:
            lines.append("- {}".format(story.get("title") or story.get("situation") or ""))
    names = list(((getattr(profile, "event", None) or {}) if profile is not None else {}).get("researched_names") or [])
    if names:
        lines.append("Participants (opted-in): {}".format(", ".join(names)))
    closing = list((prep or {}).get("closing_questions") or [])
    if closing:
        lines.append("Closing questions:")
        for item in closing[:3]:
            lines.append("- {}".format(item))
    return _trim("\n".join(lines), LIVE_TOKEN_CAP)


def resolve_coding_language(question="", session=None, screen_hint=""):
    blob = " ".join((question or "", screen_hint or "")).lower()
    for hint, name in _LANG_HINTS:
        if hint in blob:
            return name
    default = getattr(session, "coding_language", "") if session is not None else ""
    return (default or "Python").strip() or "Python"


def should_search_now(question, research=None):
    """Search breaking/latest questions; reuse a fresh dossier otherwise."""
    if not needs_web_search(question):
        return False
    lowered = (question or "").lower()
    if any(part in lowered for part in _BREAKING):
        return True
    kind = question_kind(question)
    claims = list((research or {}).get("claims") or [])
    fresh = (research or {}).get("status") in ("complete", "partial") and bool(claims)
    if fresh and kind in ("why_us", "hire_me", "salary", "closing"):
        return False
    return True


def extra_keyterms(research=None, prep=None, profile=None):
    terms = []
    if profile is not None:
        for name in (getattr(profile, "event", None) or {}).get("researched_names") or ():
            terms.append(name)
        if getattr(profile, "title", ""):
            terms.append(profile.title)
    for claim in (research or {}).get("claims") or ():
        if claim.get("stage") in ("products", "company") and claim.get("text"):
            token = (claim.get("text") or "").split(".")[0]
            if 3 < len(token) < 40:
                terms.append(token)
            if len(terms) >= 12:
                break
    return terms
