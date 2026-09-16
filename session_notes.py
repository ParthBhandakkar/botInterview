"""session_notes.py — Live transcript plus notes.md when the session ends."""

import os
import re
from datetime import datetime

from answer_format import card_plain_text
import session_config

NOTES_PROMPT = """You write interview / call notes for the candidate.

Use the transcript. Output markdown with these headings:
## Key points
## Questions asked
## How you answered
## Action items

Be concise. No fluff. Action items are follow-ups the candidate should do.
"""
NOTES_TRANSCRIPT_CHARS = 14000


def slug_company(name):
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "session").lower()).strip("-")
    return slug or "session"


def new_session_dir(company, now=None, profile_id=""):
    session_config.ensure_session_dirs()
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M")
    suffix = slug_company(company)
    if profile_id:
        suffix = "{}-{}".format(suffix, slug_company(profile_id))
    base = os.path.join(session_config.SESSIONS_DIR, "{}-{}".format(stamp, suffix))
    path = base
    index = 2
    while os.path.exists(path):
        path = "{}-{}".format(base, index)
        index += 1
    os.makedirs(path, exist_ok=True)
    return path


def transcript_path(session_dir):
    return os.path.join(session_dir, "transcript.txt")


def notes_path(session_dir):
    return os.path.join(session_dir, "notes.md")


def overlay_log_path(session_dir):
    return os.path.join(session_dir, "overlay.log")


def append_transcript(session_dir, speaker, text, elapsed_s=None):
    body = (text or "").strip()
    if not body:
        return
    stamp = ""
    if elapsed_s is not None:
        minutes, secs = divmod(max(0, int(elapsed_s)), 60)
        stamp = "[{:02d}:{:02d}] ".format(minutes, secs)
    line = "{}{}: {}\n".format(stamp, speaker, body)
    path = transcript_path(session_dir)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line)


def append_card(session_dir, card):
    dump = card_plain_text(card)
    if not dump:
        return
    path = transcript_path(session_dir)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("\n--- answer ---\n")
        handle.write(dump)
        handle.write("\n")


def read_transcript(session_dir):
    path = transcript_path(session_dir)
    if not os.path.isfile(path):
        return ""
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def write_notes_file(session_dir, markdown):
    path = notes_path(session_dir)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write((markdown or "").strip() + "\n")
    return path


def trim_transcript(text, max_chars=NOTES_TRANSCRIPT_CHARS):
    """Keep the tail so Groq notes stay under the 8k TPM cap."""
    body = (text or "").strip()
    if len(body) <= max_chars:
        return body
    return "[transcript truncated]\n" + body[-max_chars:]


def notes_messages(transcript, company="", title=""):
    header = "Company: {}\nRole: {}\n\nTRANSCRIPT:\n{}".format(
        company or "(none)",
        title or "(none)",
        trim_transcript(transcript) or "(empty)",
    )
    return [
        {"role": "system", "content": NOTES_PROMPT},
        {"role": "user", "content": header},
    ]


def fallback_notes(transcript, company="", title=""):
    """Local notes.md when Groq is over the token cap or offline."""
    asked = []
    cue = re.compile(
        r"\b(how|what|why|could you|can you|walk me|tell me|describe|explain)\b",
        re.IGNORECASE,
    )
    for raw in (transcript or "").splitlines():
        line = raw or ""
        if line.startswith("[") and "] " in line[:10]:
            line = line.split("] ", 1)[1]
        if not line.startswith("Interviewer:"):
            continue
        bit = line.split(":", 1)[1].strip()
        if not bit:
            continue
        if "?" in bit or cue.search(bit):
            asked.append("- {}".format(bit))
    body = "\n".join(asked[:40]) or "- (none parsed)"
    return (
        "# Session notes\n\n"
        "**Company:** {}\n**Role:** {}\n\n"
        "## Key points\n"
        "- Full live transcript is in transcript.txt in this folder.\n"
        "- Notes below were built locally because the notes LLM was skipped or too large.\n\n"
        "## Questions asked\n{}\n\n"
        "## How you answered\n"
        "- Each overlay card is stored under `--- answer ---` in transcript.txt.\n\n"
        "## Action items\n"
        "- Re-read the weakest answers in transcript.txt and tighten the story.\n"
    ).format(company or "(none)", title or "(none)", body)
