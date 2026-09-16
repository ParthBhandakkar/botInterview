"""debrief_engine.py — Evidence-backed bands plus a labeled estimated trend."""

import json
import os
import time

from debrief_metrics import summarize_metrics
from job_store import atomic_write_json, load_json
from session_events import candidate_evidence_available, load_events, write_status
from session_notes import fallback_notes, read_transcript

DIMENSIONS = ("clarity", "structure", "specificity", "relevance", "role_depth")
BANDS = ("weak", "developing", "solid", "strong")
CHUNK_CHARS = 10000


def debrief_paths(session_dir):
    return {
        "json": os_path(session_dir, "debrief.json"),
        "md": os_path(session_dir, "debrief.md"),
        "partial": os_path(session_dir, "debrief_partial.json"),
    }


def os_path(folder, name):
    return os.path.join(folder, name)


def chunk_transcript(text, max_chars=CHUNK_CHARS):
    body = (text or "").strip()
    if not body:
        return []
    chunks = []
    start = 0
    while start < len(body):
        chunks.append(body[start : start + max_chars])
        start += max_chars
    return chunks


def estimate_trend(metrics, bands):
    """0-100 direction only. Not a calibrated grade."""
    score = 40
    mean = metrics.get("mean_answer_words") or 0
    if mean >= 40:
        score += 10
    elif mean < 12:
        score -= 8
    for band in bands.values():
        score += {"weak": -6, "developing": 0, "solid": 8, "strong": 14}.get(band, 0)
    return max(0, min(100, score))


def fallback_bands(metrics):
    mean = metrics.get("mean_answer_words") or 0
    base = "developing"
    if mean >= 50:
        base = "solid"
    elif mean < 10:
        base = "weak"
    return {name: base for name in DIMENSIONS}


def fallback_debrief(session_dir, events=None, transcript="", company="", title=""):
    events = events if events is not None else load_events(session_dir)
    metrics = summarize_metrics(events)
    enough = candidate_evidence_available(events) or metrics.get("candidate_speech")
    bands = fallback_bands(metrics) if enough else {name: "not_enough_evidence" for name in DIMENSIONS}
    questions = []
    for event in events or ():
        if event.get("type") in ("question_fire", "practice_turn") or (
            event.get("type") == "speech" and event.get("speaker") == "Interviewer" and "?" in (event.get("text") or "")
        ):
            questions.append(
                {
                    "question": event.get("text") or event.get("question") or "",
                    "worked": "Answer is in the transcript." if enough else "No candidate speech captured.",
                    "improve": "Add a specific result and your role." if enough else "Enable candidate mic in practice.",
                    "stronger": "",
                    "drill": "Retell the story in 45 seconds with one number.",
                    "evidence": (event.get("text") or "")[:240],
                }
            )
    payload = {
        "schema_version": 1,
        "status": "complete" if enough else "not_enough_evidence",
        "bands": bands,
        "estimated_trend": estimate_trend(metrics, fallback_bands(metrics)) if enough else None,
        "estimated_trend_note": "Estimated direction only, not a calibrated grade.",
        "metrics": metrics,
        "questions": questions[:20],
        "strongest": max(bands, key=lambda k: BANDS.index(bands[k]) if bands[k] in BANDS else -1) if enough else "",
        "weakest": min(bands, key=lambda k: BANDS.index(bands[k]) if bands[k] in BANDS else 99) if enough else "",
        "notes_markdown": fallback_notes(transcript, company, title),
    }
    return payload


def parse_debrief_json(raw):
    blob = (raw or "").strip()
    start = blob.find("{")
    end = blob.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(blob[start : end + 1])
    except json.JSONDecodeError:
        return None
    bands = data.get("bands") or {}
    cleaned = {}
    for name in DIMENSIONS:
        value = bands.get(name) or "not_enough_evidence"
        cleaned[name] = value if value in BANDS or value == "not_enough_evidence" else "not_enough_evidence"
    data["bands"] = cleaned
    return data


def render_debrief_markdown(payload):
    lines = ["# Session debrief", ""]
    if payload.get("status") == "not_enough_evidence":
        lines.append("Candidate-performance evidence was not available (no self-mic transcript).")
        lines.append("")
    lines.append("## Dimensions")
    for name in DIMENSIONS:
        lines.append("- {}: {}".format(name.replace("_", " ").title(), (payload.get("bands") or {}).get(name)))
    trend = payload.get("estimated_trend")
    if trend is not None:
        lines.append("")
        lines.append("Estimated trend (not a grade): {}".format(trend))
        lines.append(payload.get("estimated_trend_note") or "")
    lines.append("")
    lines.append("## Questions")
    for item in payload.get("questions") or ():
        lines.append("### {}".format(item.get("question") or "(question)"))
        lines.append("- Worked: {}".format(item.get("worked") or ""))
        lines.append("- Improve: {}".format(item.get("improve") or ""))
        lines.append("")
    return "\n".join(lines)


def save_debrief(session_dir, payload):
    paths = debrief_paths(session_dir)
    atomic_write_json(paths["json"], payload)
    write_debrief_md(paths["md"], render_debrief_markdown(payload))
    write_status(session_dir, debrief_status="ready")
    return payload


def write_debrief_md(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write((text or "").strip() + "\n")


def generate_debrief(
    session_dir,
    complete_fn=None,
    company="",
    title="",
    sleeper=None,
    should_cancel=None,
):
    sleeper = sleeper or time.sleep
    events = load_events(session_dir)
    transcript = read_transcript(session_dir)
    payload = fallback_debrief(session_dir, events=events, transcript=transcript, company=company, title=title)
    if complete_fn and payload.get("status") != "not_enough_evidence":
        chunks = chunk_transcript(transcript)
        partial = load_json(debrief_paths(session_dir)["partial"]) or {"chunks": []}
        done = list(partial.get("chunks") or [])
        for index, chunk in enumerate(chunks):
            if should_cancel and should_cancel():
                break
            if index < len(done):
                continue
            try:
                raw = complete_fn(
                    [
                        {
                            "role": "system",
                            "content": "Score the transcript chunk. JSON with bands and questions. Cite quotes. No invented delivery scores.",
                        },
                        {"role": "user", "content": chunk[:8000]},
                    ]
                )
                parsed = parse_debrief_json(raw)
                done.append(parsed or {"raw": (raw or "")[:500]})
                sleeper(8)
            except Exception as exc:
                partial["error"] = str(exc)
                break
        partial["chunks"] = done
        atomic_write_json(debrief_paths(session_dir)["partial"], partial)
        if done and isinstance(done[-1], dict) and done[-1].get("bands"):
            payload["bands"].update(done[-1].get("bands") or {})
            payload["questions"] = done[-1].get("questions") or payload["questions"]
    save_debrief(session_dir, payload)
    return payload
