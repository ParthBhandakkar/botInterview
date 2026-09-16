"""interview_coach.py — How the copilot should actually answer in a live interview."""

import re

TECHNIQUE_GUIDE = """
INTERVIEW CRAFT (use these methods; never say the method names out loud):
- Lead with the answer in the first sentence. Then one proof from the resume. Then stop so they can follow up.
- One thread only. Quantify when the resume has a number. Do not read a CV.
- Sound like a conversation: contractions, at most two ... breaths, no lecture.

Tell me about yourself / walk through your resume:
- Three beats: what you do now, one proof, why you are here. Past-present-future. Not your life story.

Behavioral (a time you..., conflict, fail, proud, challenge):
- Mini STAR in a few sentences: situation in a clause, the action you owned, a result. Past tense. Say your part, not only "we".

Strength:
- One strength this job can use, one proof, stop.

Weakness:
- Real, not fatal for this role. What you changed. How it looks now. Never "I work too hard".

Technical:
- Plain-language answer first, then one resume example. If you do not know, say so and how you would find out.

Why us / why this role / why hire you:
- One specific fact about them (from search if you have it) plus one resume proof of fit. Curious, not flattering.

Salary / compensation:
- Do not invent a number. Prefer flexibility and aligning with their band. If search found a public range, use it loosely.

Do you have questions for us:
- Ask one or two questions about their current work, a recent product or news fact, or how this role measures success. Not vacation or "what is the culture".

If you searched: weave in at most one concrete public fact. Never mention websites, blogs, or "I looked it up".
"""

REGULAR_GUIDE = """
MEETING CRAFT:
- Lead with the point, then one proof, then stop.
- Recap decisions and owners when they ask what happened.
- Do not invent commitments or numbers.
"""

_KIND_PATTERNS = (
    (
        "greeting",
        re.compile(
            r"^\s*(hi|hello|hey|yo|howdy|good (morning|afternoon|evening)|who are you)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "intro",
        re.compile(
            r"\b(tell me about yourself|introduce yourself|walk me through|"
            r"your (resume|background|experience)|about yourself|"
            r"recent project|your project)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "salary",
        re.compile(
            r"\b(salary|compensation|ctc|pay|package|expected (pay|salary)|notice period)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "closing",
        re.compile(
            r"\b((any|your) questions|questions for (me|us)|do you have a question)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "why_us",
        re.compile(
            r"\b(why (this|our) (company|role|team)|why us|work here|join us|"
            r"know about (us|the company)|our (company|product|mission|culture))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "hire_me",
        re.compile(r"\b(why should we hire|why hire you|why you for this)\b", re.IGNORECASE),
    ),
    (
        "weakness",
        re.compile(r"\b(weakness|weaknesses|area of improvement|improve on)\b", re.IGNORECASE),
    ),
    (
        "strength",
        re.compile(r"\b(strength|strengths|greatest strength)\b", re.IGNORECASE),
    ),
    (
        "behavioral",
        re.compile(
            r"\b(tell me about a time|a time you|conflict|failed|failure|mistake|"
            r"proud|challenge|difficult (person|situation)|disagreed)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "coding",
        re.compile(
            r"\b(implement|write a function|reverse a|leetcode|binary tree|"
            r"linked list|two pointers|stringbuilder|atoi|in java|in python|"
            r"in c\+\+|source code)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "case",
        re.compile(
            r"\b(imagine|suppose|you'?re given|"
            r"how would you (structure|prioritize|synthesize|rank)|"
            r"issue tree|framework|title slide|one deck|recommendation slide|"
            r"\bdeck\b|\bslides?\b|recommendation|"
            r"ceo (asks|wants)|imagine the ceo)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "tooling",
        re.compile(
            r"\b(excel|google sheets|spreadsheet|formula|pivot|"
            r"xlookup|sumifs|vlookup|power bi|tableau|sql|pandas)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_design",
        re.compile(
            r"\b(system design|design a (service|system|url shortener|chat app)|"
            r"scale to|load balancer|rate limit|cap theorem|eventual consistency)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "technical",
        re.compile(
            r"\b(explain|how would you|how do you|what is the difference|"
            r"design|complexity|algorithm|architect)\b",
            re.IGNORECASE,
        ),
    ),
)

_HINTS = {
    "greeting": (
        "Short hello only: name, role, company. One or two sentences. No resume dump."
    ),
    "intro": (
        "Past-present-future: current role, one proof, why you are in this room. "
        "About 45 seconds of speech, not a biography."
    ),
    "salary": (
        "No invented number. Stay flexible and offer to align with their band. "
        "If search found a public range, use it loosely."
    ),
    "closing": (
        "You may ask. One or two sharp questions about their work or a fresh public fact. "
        "Not benefits, culture-as-a-cliche, or a panel of questions."
    ),
    "why_us": (
        "One concrete fact about them plus one resume proof you fit. Curious, not gushy."
    ),
    "hire_me": (
        "Three beats: skill they need, proof you have it, how you would help in the first months."
    ),
    "weakness": (
        "Real weakness, the fix you ran, how it looks now. Not a humblebrag."
    ),
    "strength": "One strength this job uses, one proof, stop.",
    "behavioral": (
        "Mini STAR: scene, your action, a result. One story. Past tense. Name your part."
    ),
    "coding": (
        "Include a CODE block in the required language. Key Steps: approach, "
        "complexity, edge cases. ANSWER is the spoken walkthrough."
    ),
    "system_design": (
        "Start with requirements, then APIs, storage, and one failure mode. "
        "Do not jump to code unless they asked to implement."
    ),
    "case": (
        "Answer the case with a 3-5 bucket structure, one metric per bucket, "
        "then the recommendation. Resume only if it fits in one clause."
    ),
    "tooling": (
        "Give exact functions, formulas, or queries and the steps in order. "
        "Do not pivot to a software-design story."
    ),
    "technical": (
        "Answer the idea in plain words first, then one resume example. No textbook dump. "
        "CODE only if they asked you to write code."
    ),
    "meeting": (
        "Meeting point first. Recap the decision or owner. Do not invent commitments."
    ),
    "default": (
        "Answer the question they actually asked, in their domain. One proof only if it fits."
    ),
}

_SEARCH_KINDS = frozenset(("why_us", "hire_me", "salary", "closing"))
_STORY_KINDS = frozenset(
    ("greeting", "intro", "behavioral", "weakness", "strength")
)


def question_kind(question):
    """Classify a live interview question for coaching and search."""
    text = (question or "").strip()
    if not text:
        return "default"
    for kind, pattern in _KIND_PATTERNS:
        if pattern.search(text):
            return kind
    return "default"


def reply_hint(question, mode="interview"):
    """Coach notes for this turn. The candidate must never read these aloud."""
    if (mode or "interview").lower() == "regular":
        kind = question_kind(question)
        extra = _HINTS.get("meeting")
        return "Question type: {}. {}".format(kind, extra)
    kind = question_kind(question)
    return "Question type: {}. {}".format(kind, _HINTS.get(kind, _HINTS["default"]))


def with_turn_coaching(base_prompt, question, mode="interview"):
    """Append per-question interview craft. Never meant to be spoken."""
    return "{}\n\nTHIS TURN (coach notes, never speak these words):\n{}".format(
        base_prompt, reply_hint(question, mode=mode)
    )


def kind_needs_web_search(kind):
    """Company-fit, pay, and closing questions benefit from a live lookup."""
    return kind in _SEARCH_KINDS


def kind_is_resume_story(kind):
    """Greetings and personal stories should not hit the web."""
    return kind in _STORY_KINDS
