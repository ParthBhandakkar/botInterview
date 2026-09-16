"""prep_engine.py — Resume/JD fit mapping and STAR anchors. No invented experience."""

import re

from job_store import atomic_write_json, load_json, prep_path

MUST_MARKERS = (
    "required",
    "must have",
    "must-have",
    "minimum",
    "years of",
    "proficient",
    "experience with",
)
NICE_MARKERS = ("nice to have", "nice-to-have", "preferred", "plus", "bonus")
_BULLET = re.compile(r"^\s*(?:[-*]|\d+[.)])\s+(.*)")


def split_requirements(job_description):
    must = []
    nice = []
    for raw in (job_description or "").splitlines():
        line = raw.strip()
        match = _BULLET.match(line)
        text = (match.group(1) if match else line).strip()
        if len(text) < 8:
            continue
        lowered = text.lower()
        if any(marker in lowered for marker in NICE_MARKERS):
            nice.append(text)
        elif any(marker in lowered for marker in MUST_MARKERS) or match:
            must.append(text)
    if not must and not nice:
        blob = " ".join((job_description or "").split())
        if blob:
            must.append(blob[:240])
    return must[:16], nice[:12]


def _tokens(text):
    return {part for part in re.findall(r"[a-zA-Z][a-zA-Z0-9+#.]{2,}", (text or "").lower())}


def map_requirement(requirement, resume_text):
    """strong / partial / gap from exact resume overlap. Never invents work."""
    req_tokens = _tokens(requirement)
    resume_tokens = _tokens(resume_text)
    if not req_tokens:
        return {"text": requirement, "kind": "must", "fit": "gap", "evidence": ""}
    overlap = req_tokens & resume_tokens
    ratio = len(overlap) / max(1, len(req_tokens))
    evidence = ""
    if overlap:
        for line in (resume_text or "").splitlines():
            lowered = line.lower()
            if any(token in lowered for token in list(overlap)[:4]) and len(line.strip()) > 12:
                evidence = line.strip()[:240]
                break
    if ratio >= 0.45 and evidence:
        fit = "strong"
    elif overlap and evidence:
        fit = "partial"
    else:
        fit = "gap"
        evidence = ""
    return {
        "text": requirement,
        "kind": "must",
        "fit": fit,
        "evidence": evidence,
    }


def extract_star_anchors(resume_text, limit=6):
    """Editable STAR shells from resume lines. Empty fields stay empty."""
    anchors = []
    for line in (resume_text or "").splitlines():
        text = line.strip(" -*\t")
        if len(text) < 24:
            continue
        if not re.search(r"\d|built|led|shipped|designed|improved|reduced|launched", text, re.I):
            continue
        anchors.append(
            {
                "title": text[:80],
                "situation": text[:160],
                "task": "",
                "action": "",
                "result": "",
            }
        )
        if len(anchors) >= limit:
            break
    return anchors[: max(4, min(limit, len(anchors)))] or [
        {"title": "Add a STAR story", "situation": "", "task": "", "action": "", "result": ""}
    ]


def closing_questions(company, title, research=None):
    facts = []
    for claim in (research or {}).get("claims") or ():
        if claim.get("stage") in ("news", "products", "values") and not claim.get("inferred"):
            facts.append(claim.get("text") or "")
    questions = []
    if facts:
        questions.append("What does success look for this {} role in the next two quarters given {}?".format(title or "role", facts[0][:80]))
    questions.append("How does the {} team measure the first 90 days?".format(company or "team"))
    questions.append("What is the hardest unsolved problem on the roadmap right now?")
    return questions[:6]


def gap_responses(mapped):
    replies = []
    for item in mapped:
        if item.get("fit") != "gap":
            continue
        replies.append(
            "I have not used {} in production. Closest proof is nearby work on the resume, and I would ramp with a scoped first project.".format(
                (item.get("text") or "that skill")[:80]
            )
        )
        if len(replies) >= 6:
            break
    return replies


def empty_prep():
    return {
        "schema_version": 1,
        "requirements": [],
        "stories": [],
        "closing_questions": [],
        "gap_responses": [],
        "priority_ids": [],
        "questions": [],
    }


def load_prep(profile_id, base=None):
    payload = load_json(prep_path(profile_id, base))
    if not isinstance(payload, dict):
        return empty_prep()
    data = empty_prep()
    data.update(payload)
    return data


def save_prep(profile_id, payload, base=None):
    atomic_write_json(prep_path(profile_id, base), payload)
    return payload


def build_fit_pack(profile, resume_text, research=None, base=None):
    must, nice = split_requirements(profile.job_description or "")
    mapped = []
    for text in must:
        item = map_requirement(text, resume_text)
        item["kind"] = "must"
        mapped.append(item)
    for text in nice:
        item = map_requirement(text, resume_text)
        item["kind"] = "nice"
        mapped.append(item)
    prep = load_prep(profile.profile_id, base)
    prep["requirements"] = mapped
    prep["stories"] = prep.get("stories") or extract_star_anchors(resume_text)
    prep["closing_questions"] = closing_questions(profile.company, profile.title, research)
    prep["gap_responses"] = gap_responses(mapped)
    save_prep(profile.profile_id, prep, base)
    return prep
