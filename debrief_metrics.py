"""debrief_metrics.py — Local delivery stats. No invented scores."""

import re

from session_events import is_candidate_speaker

FILLERS = re.compile(r"\b(um+|uh+|like|you know|sort of|kind of)\b", re.I)


def _text(event):
    return (event.get("text") or event.get("answer") or "").strip()


def question_count(events):
    n = 0
    for event in events or ():
        if event.get("type") in ("question_fire", "practice_turn"):
            n += 1
        elif event.get("type") == "speech" and (event.get("speaker") or "") == "Interviewer":
            if "?" in _text(event):
                n += 1
    return n


def answer_lengths(events):
    lengths = []
    for event in events or ():
        if event.get("type") == "speech" and is_candidate_speaker(event.get("speaker")):
            lengths.append(len(_text(event).split()))
        if event.get("type") == "practice_turn":
            lengths.append(len((_event_answer(event)).split()))
    return lengths


def _event_answer(event):
    return event.get("answer") or event.get("text") or ""


def talk_share(events):
    cand = 0
    other = 0
    for event in events or ():
        words = len(_text(event).split())
        if event.get("type") not in ("speech", "practice_turn"):
            continue
        if is_candidate_speaker(event.get("speaker")) or event.get("type") == "practice_turn":
            cand += words
        elif event.get("speaker") == "Interviewer":
            other += words
    total = cand + other
    if total <= 0:
        return None
    return round(cand / total, 3)


def filler_counts(events):
    total = 0
    for event in events or ():
        if not (is_candidate_speaker(event.get("speaker")) or event.get("type") == "practice_turn"):
            continue
        total += len(FILLERS.findall(_text(event) or _event_answer(event)))
    return total


def estimated_pace_wpm(events):
    """Words per minute from candidate speech with response timing."""
    words = 0
    seconds = 0.0
    for event in events or ():
        start = event.get("response_start")
        end = event.get("response_end")
        if start is None or end is None:
            continue
        if not (is_candidate_speaker(event.get("speaker")) or event.get("type") == "practice_turn"):
            continue
        duration = float(end) - float(start)
        if duration <= 0:
            continue
        words += len((_text(event) or _event_answer(event)).split())
        seconds += duration
    if seconds < 3 or words < 8:
        return None
    return round(words / (seconds / 60.0), 1)


def summarize_metrics(events, candidate_speech=None):
    if candidate_speech is None:
        candidate_speech = any(
            is_candidate_speaker(event.get("speaker")) or event.get("type") == "practice_turn"
            for event in events or ()
        )
    lengths = answer_lengths(events)
    return {
        "question_count": question_count(events),
        "answer_lengths": lengths,
        "mean_answer_words": round(sum(lengths) / len(lengths), 1) if lengths else 0,
        "talk_share": talk_share(events) if candidate_speech else None,
        "filler_count": filler_counts(events) if candidate_speech else None,
        "estimated_pace_wpm": estimated_pace_wpm(events) if candidate_speech else None,
        "candidate_speech": bool(candidate_speech),
    }
