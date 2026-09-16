"""job_profile.py — Versioned job workspace records and compact claims."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone

SCHEMA_VERSION = 1
POSTING_CHAR_CAP = 60000
_SLUG = re.compile(r"[^a-z0-9]+")


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def slug_part(text, fallback="job"):
    slug = _SLUG.sub("-", (text or "").lower()).strip("-")
    return slug[:40] or fallback


def make_profile_id(company, title, job_url=""):
    """Stable id from company, role, and URL. Hash suffix avoids collisions."""
    company = (company or "").strip()
    title = (title or "").strip()
    url = (job_url or "").strip()
    raw = "|".join((company.lower(), title.lower(), url.lower()))
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
    return "{}-{}-{}".format(slug_part(company, "co"), slug_part(title, "role"), digest)


@dataclass
class Citation:
    title: str = ""
    url: str = ""
    accessed_at: str = ""
    snippet: str = ""
    published_at: str = ""
    kind: str = "web"


@dataclass
class Claim:
    text: str = ""
    citation_ids: list = field(default_factory=list)
    confidence: str = "unknown"
    inferred: bool = False


@dataclass
class CalendarEventSummary:
    event_id: str = ""
    summary: str = ""
    start: str = ""
    end: str = ""
    description: str = ""
    organizer_name: str = ""
    attendee_names: list = field(default_factory=list)
    company_domains: list = field(default_factory=list)
    researched_names: list = field(default_factory=list)


@dataclass
class JobProfile:
    schema_version: int = SCHEMA_VERSION
    profile_id: str = ""
    company: str = ""
    title: str = ""
    job_url: str = ""
    job_description: str = ""
    resume_path: str = ""
    document_paths: list = field(default_factory=list)
    coding_language: str = ""
    auto_screen_context: bool = False
    screen_target: str = "foreground"
    language: str = "en"
    model: str = "openai/gpt-oss-120b"
    answer_length: str = "medium"
    archived: bool = False
    created_at: str = ""
    updated_at: str = ""
    event: dict = field(default_factory=dict)
    practice_defaults: dict = field(default_factory=dict)
    session_summaries: list = field(default_factory=list)
    research_status: str = "none"

    def ensure_ids(self):
        if not self.profile_id:
            self.profile_id = make_profile_id(self.company, self.title, self.job_url)
        stamp = utc_now()
        if not self.created_at:
            self.created_at = stamp
        self.updated_at = stamp
        return self


def _coerce(cls, payload):
    if not isinstance(payload, dict):
        return cls()
    allowed = {item.name for item in fields(cls)}
    data = {key: payload[key] for key in payload if key in allowed}
    return cls(**data)


def profile_from_dict(payload):
    """Validate and coerce a dict into a JobProfile. Bad JSON becomes empty."""
    if not isinstance(payload, dict):
        return JobProfile()
    profile = _coerce(JobProfile, payload)
    try:
        profile.schema_version = int(payload.get("schema_version") or SCHEMA_VERSION)
    except (TypeError, ValueError):
        profile.schema_version = SCHEMA_VERSION
    profile.document_paths = (
        list(profile.document_paths) if isinstance(profile.document_paths, (list, tuple)) else []
    )
    profile.session_summaries = (
        list(profile.session_summaries)
        if isinstance(profile.session_summaries, (list, tuple))
        else []
    )
    profile.event = dict(profile.event) if isinstance(profile.event, dict) else {}
    profile.practice_defaults = (
        dict(profile.practice_defaults)
        if isinstance(profile.practice_defaults, dict)
        else {}
    )
    if profile.screen_target not in ("foreground", "monitor"):
        profile.screen_target = "foreground"
    if not profile.profile_id:
        profile.profile_id = make_profile_id(profile.company, profile.title, profile.job_url)
    return profile


def profile_to_dict(profile):
    data = asdict(profile)
    data["schema_version"] = SCHEMA_VERSION
    return data


def compact_profile(profile):
    """Small snapshot frozen into a live session directory."""
    data = profile_to_dict(profile)
    data.pop("session_summaries", None)
    return data


def citation_from_dict(payload):
    return _coerce(Citation, payload or {})


def claim_from_dict(payload):
    item = _coerce(Claim, payload or {})
    item.citation_ids = list(item.citation_ids or [])
    if item.confidence not in ("high", "medium", "low", "unknown"):
        item.confidence = "unknown"
    return item


def dumps_pretty(payload):
    return json.dumps(payload, indent=2, ensure_ascii=True)


def profile_from_session(config):
    """Build a workspace record from live session fields."""
    return JobProfile(
        profile_id=getattr(config, "profile_id", "") or "",
        company=getattr(config, "company", "") or "",
        title=getattr(config, "title", "") or "",
        job_url=getattr(config, "job_url", "") or "",
        job_description=getattr(config, "job_description", "") or "",
        resume_path=getattr(config, "resume_path", "") or "",
        document_paths=list(getattr(config, "document_paths", None) or []),
        coding_language=getattr(config, "coding_language", "") or "",
        auto_screen_context=bool(getattr(config, "auto_screen_context", False)),
        screen_target=getattr(config, "screen_target", "foreground") or "foreground",
        language=getattr(config, "language", "en") or "en",
        model=getattr(config, "model", "") or "openai/gpt-oss-120b",
        answer_length=getattr(config, "answer_length", "medium") or "medium",
        practice_defaults=dict(getattr(config, "practice_defaults", None) or {}),
        event={},
    )
