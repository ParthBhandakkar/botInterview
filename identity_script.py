"""
identity_script.py — Enrollment timings and the read-aloud voice pages.

dots.tts is zero-shot: keep about 10 seconds of matching audio.
Page 1 is packed with English sounds so those first seconds are useful. Later
pages capture natural interview English; they are not fed into the live clone.
"""

import os

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

if load_dotenv is not None:
    load_dotenv()

CANDIDATE_NAME = (os.getenv("CANDIDATE_NAME") or "Ashutosh Shukla").strip()
CLIP_SECONDS = 8
VOICE_SECONDS = 60
PAGE_SECONDS = 15
PRE_ROLL = 3
# A previous 25s take is not enough; trim can shave a few seconds off 60.
MIN_ENROLL_VOICE_SECONDS = 40


def voice_pages(name=None):
    """Four ~15-second paragraphs. Read whatever is on screen; it advances."""
    speaker = (name or CANDIDATE_NAME).strip() or "Ashutosh Shukla"
    return (
        (
            "The beige hue on the waters of the loch impressed all. "
            "Please call Stella, ask her to bring six spoons of fresh snow peas, "
            "five thick slabs of blue cheese, and a snack for Bob."
        ),
        (
            "Hi, I am {name}. I am sitting for a video interview as a software "
            "engineer. I explain my work clearly, at a normal pace, the same way "
            "I would on a real call."
        ).format(name=speaker),
        (
            "Yesterday I fixed a bug in our Python API. The request used JSON, "
            "hashed a token, then queried Postgres. We shipped the patch after "
            "tests passed on Windows and Linux."
        ),
        (
            "My number is six four two, nine zero eight. Can you hear the "
            "difference between think and sink? I usually join Zoom at nine thirty. "
            "Thanks, that is all for now."
        ),
    )


def page_for_elapsed(elapsed, page_seconds=PAGE_SECONDS, page_count=None):
    """Which script page to show after `elapsed` seconds of recording."""
    count = len(voice_pages()) if page_count is None else page_count
    if count <= 1:
        return 0
    return min(count - 1, max(0, int(elapsed) // int(page_seconds)))


def full_voice_script(name=None):
    return "\n\n".join(voice_pages(name))


def clone_prompt_text(name=None):
    """Transcript of the first enrollment page (~10-15s). dots.tts needs a match."""
    return voice_pages(name)[0]
