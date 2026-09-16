"""practice_engine.py — Role-aware mock scenarios and adaptive follow-ups."""

from question_bank import SCENARIOS, priority_questions

DIFFICULTIES = ("easy", "medium", "hard")
DEFAULT_COUNTS = {"easy": 4, "medium": 6, "hard": 8}


def scenario_catalog():
    labels = {
        "general": "General",
        "coding": "Coding",
        "system_design": "System Design",
        "behavioral": "Behavioral",
        "product_case": "Product Case",
        "data_ml": "Data / ML",
        "salary": "Salary",
        "recruiter": "Recruiter",
    }
    return [(key, labels[key]) for key in SCENARIOS]


def requires_candidate_mic(mode="take"):
    return mode == "take"


def pick_practice_questions(prep, scenario="general", count=6, difficulty="medium"):
    wanted = count or DEFAULT_COUNTS.get(difficulty, 6)
    bank = list((prep or {}).get("questions") or [])
    pinned = priority_questions(prep or {}, limit=20)
    ordered = []
    seen = set()
    for item in pinned + [q for q in bank if q.get("scenario") == scenario] + bank:
        qid = item.get("id")
        if qid in seen:
            continue
        seen.add(qid)
        ordered.append(item)
        if len(ordered) >= wanted:
            break
    return ordered


def adaptive_followup(answer, question):
    text = (answer or "").strip()
    if len(text.split()) < 12:
        return "Can you add a concrete example with a number or a trade-off?"
    if "we " in text.lower() and " i " not in (" " + text.lower()):
        return "What was your part versus the team?"
    followups = (question or {}).get("followups") or []
    if followups:
        return followups[0]
    return "What would you do differently next time?"


def practice_complete(asked, planned):
    return int(asked or 0) >= int(planned or 0) and int(planned or 0) > 0


def next_practice_from_debrief(debrief):
    weak = (debrief or {}).get("weakest") or (debrief or {}).get("weakest_dimension") or ""
    mapping = {
        "clarity": "general",
        "structure": "product_case",
        "specificity": "behavioral",
        "relevance": "general",
        "role_depth": "system_design",
        "technical": "coding",
    }
    return mapping.get(weak, "behavioral")
