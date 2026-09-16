"""session_events.py — Append-only JSONL events plus mock speaker routing."""

import json
import os
from datetime import datetime, timezone

from job_store import atomic_write_json, load_json

EVENT_TYPES = (
    "session_start",
    "session_end",
    "speech",
    "question_fire",
    "card",
    "practice_turn",
    "screen",
    "error",
    "debrief_status",
)


def events_path(session_dir):
    return os.path.join(session_dir, "events.jsonl")


def status_path(session_dir):
    return os.path.join(session_dir, "status.json")


def utc_stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def new_event(kind, elapsed_s=0, **fields):
    payload = {
        "ts": utc_stamp(),
        "elapsed_s": round(float(elapsed_s or 0), 3),
        "type": kind if kind in EVENT_TYPES else "error",
    }
    payload.update(fields)
    return payload


def append_event(session_dir, event):
    os.makedirs(session_dir, exist_ok=True)
    line = json.dumps(event, ensure_ascii=True)
    path = events_path(session_dir)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
    return event


def load_events(session_dir):
    """Skip a truncated final JSONL line."""
    path = events_path(session_dir)
    if not os.path.isfile(path):
        return []
    items = []
    with open(path, "r", encoding="utf-8") as handle:
        raw_lines = handle.read().splitlines()
    for line in raw_lines:
        text = line.strip()
        if not text:
            continue
        try:
            items.append(json.loads(text))
        except json.JSONDecodeError:
            continue
    return items


def write_status(session_dir, **fields):
    payload = load_json(status_path(session_dir)) or {}
    payload.update(fields)
    atomic_write_json(status_path(session_dir), payload)
    return payload


def load_status(session_dir):
    return load_json(status_path(session_dir)) or {}


def is_candidate_speaker(name):
    return (name or "").strip().lower() in ("candidate", "you")


def loopback_route(avatar_role):
    """Meeting/system audio. avatar_role: None, 'take', or 'give'."""
    if avatar_role == "take":
        return {"speaker": None, "feed_avatar": False, "use_gate": False}
    if avatar_role == "give":
        return {"speaker": "Interviewer", "feed_avatar": True, "use_gate": False}
    return {"speaker": "Interviewer", "feed_avatar": False, "use_gate": True}


def self_mic_route(avatar_role):
    """Candidate mouth mic."""
    if avatar_role == "take":
        return {"speaker": "Candidate", "feed_avatar": True}
    if avatar_role == "give":
        return {"speaker": "You", "feed_avatar": False}
    return {"speaker": "You", "feed_avatar": False}


def avatar_role_name(avatar):
    session = getattr(avatar, "session", None)
    if session is None or not getattr(avatar, "owns_transcripts", lambda: False)():
        return None
    role = getattr(session, "role", None)
    value = getattr(role, "value", None) or str(role or "")
    if value in ("take", "interviewer"):
        return "take"
    if value in ("give", "candidate"):
        return "give"
    return None


def candidate_evidence_available(events):
    for event in events or ():
        if event.get("type") == "speech" and is_candidate_speaker(event.get("speaker")):
            return True
    return False
