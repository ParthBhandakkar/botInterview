"""session_config.py — Local interview / regular-call session settings."""

import json
import os
from dataclasses import asdict, dataclass, field

ROOT = os.path.dirname(os.path.abspath(__file__))
SESSIONS_DIR = os.path.join(ROOT, "sessions")
LAST_SESSION_PATH = os.path.join(SESSIONS_DIR, "last_session.json")
RESUMES_DIR = os.path.join(ROOT, "Resumes")
DOCUMENTS_DIR = os.path.join(ROOT, "Documents")
DEFAULT_RESUME = os.path.join(ROOT, "resume.txt")
MAX_CONTEXT_CHARS = 12000

DEFAULT_HOTKEYS = {
    "answer": "f2",
    "chat": "f3",
    "collapse": "f4",
    "auto": "f6",
    "listen": "f7",
    "screenshot": "f8",
    "avatar": "f9",
    "quit": "f10",
    "prev": "ctrl+alt+left",
    "next": "ctrl+alt+right",
    "clear": "ctrl+alt+backspace",
    "move_left": "ctrl+shift+left",
    "move_right": "ctrl+shift+right",
    "move_up": "ctrl+shift+up",
    "move_down": "ctrl+shift+down",
    "self_listen": "ctrl+alt+m",
    "panic": "ctrl+shift+h",
}

LENGTH_WORDS = {"short": 60, "medium": 110, "long": 160}
LENGTH_TOKENS = {"short": 280, "medium": 420, "long": 640}

SESSION_MODELS = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.6-27b",
)

LANGUAGES = (
    ("en", "English"),
    ("multi", "Multi"),
    ("hi", "Hindi"),
    ("es", "Spanish"),
    ("fr", "French"),
    ("de", "German"),
    ("pt", "Portuguese"),
    ("zh", "Chinese"),
    ("ja", "Japanese"),
    ("ko", "Korean"),
    ("it", "Italian"),
    ("nl", "Dutch"),
    ("ru", "Russian"),
    ("ar", "Arabic"),
    ("tr", "Turkish"),
    ("pl", "Polish"),
    ("vi", "Vietnamese"),
    ("id", "Indonesian"),
    ("th", "Thai"),
    ("uk", "Ukrainian"),
    ("sv", "Swedish"),
    ("da", "Danish"),
    ("fi", "Finnish"),
    ("no", "Norwegian"),
    ("cs", "Czech"),
    ("ro", "Romanian"),
    ("el", "Greek"),
    ("he", "Hebrew"),
    ("ta", "Tamil"),
    ("te", "Telugu"),
    ("bn", "Bengali"),
    ("mr", "Marathi"),
    ("gu", "Gujarati"),
    ("kn", "Kannada"),
    ("ml", "Malayalam"),
    ("pa", "Punjabi"),
    ("ur", "Urdu"),
)

CODING_LANGUAGES = (
    "Python",
    "JavaScript",
    "TypeScript",
    "Java",
    "Go",
    "Kotlin",
    "C#",
    "C++",
    "Rust",
    "SQL",
    "Ruby",
    "PHP",
    "Swift",
    "R",
)


@dataclass
class SessionConfig:
    mode: str = "interview"
    company: str = ""
    title: str = ""
    job_description: str = ""
    resume_path: str = DEFAULT_RESUME
    document_paths: list = field(default_factory=list)
    language: str = "en"
    model: str = "openai/gpt-oss-120b"
    answer_length: str = "medium"
    auto_answer: bool = True
    instructions: str = ""
    save_transcript: bool = True
    transcribe_self: bool = False
    hotkeys: dict = field(default_factory=lambda: dict(DEFAULT_HOTKEYS))
    profile_id: str = ""
    job_url: str = ""
    coding_language: str = ""
    auto_screen_context: bool = False
    screen_target: str = "foreground"
    practice_defaults: dict = field(default_factory=dict)

    @property
    def is_interview(self):
        return (self.mode or "interview").lower() != "regular"

    @property
    def max_tokens(self):
        return LENGTH_TOKENS.get(self.answer_length, 420)

    @property
    def max_words(self):
        return LENGTH_WORDS.get(self.answer_length, 110)

    def groq_models(self):
        preferred = (self.model or "").strip()
        rest = [item for item in SESSION_MODELS if item != preferred]
        return [preferred] + rest if preferred else list(SESSION_MODELS)


def ensure_session_dirs():
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    os.makedirs(RESUMES_DIR, exist_ok=True)
    os.makedirs(DOCUMENTS_DIR, exist_ok=True)
    os.makedirs(os.path.join(SESSIONS_DIR, "jobs"), exist_ok=True)
    os.makedirs(os.path.join(SESSIONS_DIR, "auth"), exist_ok=True)


def list_resume_paths():
    ensure_session_dirs()
    paths = []
    if os.path.isfile(DEFAULT_RESUME):
        paths.append(DEFAULT_RESUME)
    if os.path.isdir(RESUMES_DIR):
        for name in sorted(os.listdir(RESUMES_DIR)):
            full = os.path.join(RESUMES_DIR, name)
            if os.path.isfile(full) and name.lower().endswith((".pdf", ".txt", ".md")):
                paths.append(full)
    return paths


def list_document_paths():
    ensure_session_dirs()
    paths = []
    if os.path.isdir(DOCUMENTS_DIR):
        for name in sorted(os.listdir(DOCUMENTS_DIR)):
            full = os.path.join(DOCUMENTS_DIR, name)
            if os.path.isfile(full) and name.lower().endswith((".pdf", ".txt", ".md")):
                paths.append(full)
    return paths


def load_text_file(path, limit=MAX_CONTEXT_CHARS):
    """Read txt/md/pdf. Missing files become empty string."""
    if not path or not os.path.isfile(path):
        return ""
    lowered = path.lower()
    try:
        if lowered.endswith(".pdf"):
            text = _read_pdf(path)
        else:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
    except Exception:
        return ""
    text = (text or "").strip()
    if len(text) > limit:
        text = text[:limit]
    return text


def _read_pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    reader = PdfReader(path)
    pages = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    return "\n".join(pages)


def split_context(config):
    """Resume text and extra documents as separate strings for trim order."""
    resume = ""
    if config.is_interview:
        resume = load_text_file(config.resume_path or DEFAULT_RESUME)
    docs = []
    remaining = max(1000, MAX_CONTEXT_CHARS - len(resume or ""))
    for path in config.document_paths or ():
        chunk = load_text_file(path, limit=remaining)
        if chunk:
            docs.append("DOCUMENT {}:\n{}".format(os.path.basename(path), chunk))
            remaining -= len(chunk)
            if remaining < 500:
                break
    return (resume or "").strip(), "\n\n".join(docs).strip()


def context_bundle(config):
    """Resume (interview mode) plus extra documents, capped."""
    resume, documents = split_context(config)
    return "\n\n".join(part for part in (resume, documents) if part).strip()


def save_last_session(config):
    ensure_session_dirs()
    payload = asdict(config)
    with open(LAST_SESSION_PATH, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


def load_last_session():
    if not os.path.isfile(LAST_SESSION_PATH):
        return SessionConfig()
    try:
        with open(LAST_SESSION_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        return SessionConfig()
    hotkeys = dict(DEFAULT_HOTKEYS)
    hotkeys.update(data.get("hotkeys") or {})
    if hotkeys.get("self_listen") == "ctrl+shift+m":
        hotkeys["self_listen"] = DEFAULT_HOTKEYS["self_listen"]
    if not hotkeys.get("panic"):
        hotkeys["panic"] = DEFAULT_HOTKEYS["panic"]
    return SessionConfig(
        mode=data.get("mode") or "interview",
        company=data.get("company") or "",
        title=data.get("title") or "",
        job_description=data.get("job_description") or "",
        resume_path=data.get("resume_path") or DEFAULT_RESUME,
        document_paths=list(data.get("document_paths") or []),
        language=data.get("language") or "en",
        model=data.get("model") or "openai/gpt-oss-120b",
        answer_length=data.get("answer_length") or "medium",
        auto_answer=bool(data.get("auto_answer", True)),
        instructions=data.get("instructions") or "",
        save_transcript=bool(data.get("save_transcript", True)),
        transcribe_self=bool(data.get("transcribe_self", False)),
        hotkeys=hotkeys,
        profile_id=data.get("profile_id") or "",
        job_url=data.get("job_url") or "",
        coding_language=data.get("coding_language") or "",
        auto_screen_context=bool(data.get("auto_screen_context", False)),
        screen_target=(
            data.get("screen_target")
            if data.get("screen_target") in ("foreground", "monitor")
            else "foreground"
        ),
        practice_defaults=dict(data.get("practice_defaults") or {}),
    )
