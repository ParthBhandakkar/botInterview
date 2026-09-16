"""question_bank.py — Local predicted questions with mastery, never crowd-sourced."""

import hashlib
import re

from prep_engine import load_prep, save_prep

SCENARIOS = (
    "general",
    "coding",
    "system_design",
    "behavioral",
    "product_case",
    "data_ml",
    "salary",
    "recruiter",
)

_TEMPLATES = {
    "general": (
        "Tell me about yourself and why this {title} role at {company}.",
        "Walk me through a project that proves you can do this job.",
        "Why {company}, and why now?",
    ),
    "coding": (
        "How would you implement a core data structure you used in production?",
        "Write a function to detect a cycle and explain complexity.",
        "Debug a failing test in {language}. What do you check first?",
    ),
    "system_design": (
        "Design a service that would support {company}'s core product at 10x traffic.",
        "How would you design an interview-loop scheduler with retries?",
        "Walk through APIs, storage, and failure modes for a live dashboard.",
    ),
    "behavioral": (
        "Tell me about a time you disagreed with a stakeholder.",
        "Describe a failure and what you changed afterward.",
        "Tell me about a time you had to deliver with incomplete data.",
    ),
    "product_case": (
        "How would you structure a diagnostic for a sudden drop in conversion?",
        "A CEO wants one slide. What is your recommendation and why?",
        "Prioritize three bets for {company} this quarter.",
    ),
    "data_ml": (
        "How would you detect leakage in an ML evaluation?",
        "Walk through a metric you would not trust at face value.",
        "How do you monitor a model after it ships?",
    ),
    "salary": (
        "What are your salary expectations for this {title} role?",
        "How do you think about level versus cash versus equity?",
        "When would you walk away from an offer?",
    ),
    "recruiter": (
        "Walk me through your timeline and notice period.",
        "What other processes are you in, at a high level?",
        "What would make this the offer you accept?",
    ),
}


def question_id(text):
    return hashlib.sha1(re.sub(r"\s+", " ", (text or "").strip().lower()).encode("utf-8")).hexdigest()[:12]


def normalize_question(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def seed_questions(company, title, language="Python"):
    items = []
    for scenario in SCENARIOS:
        for template in _TEMPLATES[scenario]:
            text = template.format(company=company or "this company", title=title or "this role", language=language or "Python")
            items.append(make_question(text, scenario, generated=True, rationale="Predicted from role and scenario."))
    return items


def make_question(text, scenario, generated=True, rationale="", evidence="", followups=None, anchors=None):
    body = (text or "").strip()
    return {
        "id": question_id(body),
        "text": body,
        "scenario": scenario if scenario in SCENARIOS else "general",
        "rationale": rationale or "",
        "evidence": evidence or "",
        "followups": list(followups or ["Can you be more specific?", "What was your part versus the team?"]),
        "anchors": list(anchors or []),
        "asked_count": 0,
        "mastery": "unseen",
        "generated": bool(generated),
    }


def merge_questions(existing, incoming):
    by_norm = {normalize_question(item.get("text")): item for item in existing or []}
    for item in incoming or ():
        key = normalize_question(item.get("text"))
        if not key:
            continue
        if key in by_norm:
            current = by_norm[key]
            current["asked_count"] = max(int(current.get("asked_count") or 0), int(item.get("asked_count") or 0))
            if item.get("mastery") and current.get("mastery") == "unseen":
                current["mastery"] = item["mastery"]
            continue
        by_norm[key] = item
    return list(by_norm.values())


def parse_question_batch(raw, scenario):
    items = []
    blob = raw or ""
    for line in blob.splitlines():
        text = line.strip(" -*\t")
        if len(text) < 12:
            continue
        items.append(make_question(text, scenario, generated=True, rationale="Model-predicted, not a real candidate report."))
        if len(items) >= 8:
            break
    return items


def generate_questions(profile, complete_fn=None, language="Python"):
    seeded = seed_questions(profile.company, profile.title, language=language or profile.coding_language or "Python")
    extra = []
    if complete_fn:
        groups = (SCENARIOS[0:3], SCENARIOS[3:6], SCENARIOS[6:8])
        for group in groups:
            prompt = (
                "Write 8 predicted interview questions for {} {} covering {}. "
                "One question per line. These are predictions, not real asked questions."
            ).format(profile.company, profile.title, ", ".join(group))
            try:
                raw = complete_fn([{"role": "user", "content": prompt}])
            except TypeError:
                raw = complete_fn([{"role": "user", "content": prompt}])
            extra.extend(parse_question_batch(raw, group[0]))
    return merge_questions(seeded, extra)[:40]


def learn_from_transcript(questions, transcript):
    """Add encountered interviewer questions. Never mark generated as real-asked."""
    updated = list(questions or [])
    found = []
    for raw in (transcript or "").splitlines():
        line = raw
        if line.startswith("[") and "] " in line[:10]:
            line = line.split("] ", 1)[1]
        if not line.startswith("Interviewer:"):
            continue
        text = line.split(":", 1)[1].strip()
        if "?" not in text and len(text) < 20:
            continue
        found.append(make_question(text, "general", generated=False, rationale="Seen in a local transcript."))
    merged = merge_questions(updated, found)
    by_norm = {normalize_question(item["text"]): item for item in merged}
    for item in found:
        current = by_norm.get(normalize_question(item["text"]))
        if current is not None:
            current["asked_count"] = int(current.get("asked_count") or 0) + 1
            if current.get("generated"):
                current["generated"] = False
            if current.get("mastery") == "unseen":
                current["mastery"] = "learning"
    return merged


def set_mastery(questions, question_id_value, band):
    if band not in ("unseen", "learning", "ready"):
        band = "unseen"
    for item in questions:
        if item.get("id") == question_id_value:
            item["mastery"] = band
    return questions


def priority_questions(prep, limit=20):
    by_id = {item.get("id"): item for item in prep.get("questions") or []}
    picked = []
    for qid in prep.get("priority_ids") or []:
        if qid in by_id:
            picked.append(by_id[qid])
        if len(picked) >= limit:
            return picked
    for item in prep.get("questions") or ():
        if item in picked:
            continue
        picked.append(item)
        if len(picked) >= limit:
            break
    return picked


def attach_questions(profile_id, questions, base=None):
    prep = load_prep(profile_id, base)
    prep["questions"] = merge_questions(prep.get("questions") or [], questions)
    save_prep(profile_id, prep, base)
    return prep
