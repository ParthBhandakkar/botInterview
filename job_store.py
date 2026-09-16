"""job_store.py — Atomic save/load/list for reusable job workspaces."""

import json
import os
import shutil
import tempfile

from job_profile import (
    POSTING_CHAR_CAP,
    compact_profile,
    dumps_pretty,
    profile_from_dict,
    profile_from_session,
    profile_to_dict,
)
import session_config

JOBS_DIRNAME = "jobs"
AUTH_DIRNAME = "auth"
RESERVED_SESSION_NAMES = frozenset(
    (JOBS_DIRNAME, AUTH_DIRNAME, "last_session.json", "overlay-boot.log")
)


def jobs_root(base=None):
    root = base or session_config.SESSIONS_DIR
    return os.path.join(root, JOBS_DIRNAME)


def auth_root(base=None):
    root = base or session_config.SESSIONS_DIR
    return os.path.join(root, AUTH_DIRNAME)


def profile_dir(profile_id, base=None):
    return os.path.join(jobs_root(base), profile_id)


def profile_path(profile_id, base=None):
    return os.path.join(profile_dir(profile_id, base), "profile.json")


def posting_path(profile_id, base=None):
    return os.path.join(profile_dir(profile_id, base), "posting.txt")


def research_path(profile_id, base=None):
    return os.path.join(profile_dir(profile_id, base), "research.json")


def prep_path(profile_id, base=None):
    return os.path.join(profile_dir(profile_id, base), "prep.json")


def ensure_store_dirs(base=None):
    if base is None:
        session_config.ensure_session_dirs()
    else:
        os.makedirs(base, exist_ok=True)
    os.makedirs(jobs_root(base), exist_ok=True)
    os.makedirs(auth_root(base), exist_ok=True)


def atomic_write_text(path, text):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    handle, tmp = tempfile.mkstemp(prefix=".tmp-", dir=folder, text=True)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def atomic_write_json(path, payload):
    atomic_write_text(path, dumps_pretty(payload) + "\n")


def load_json(path):
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return None


def save_profile(profile, base=None):
    profile.ensure_ids()
    ensure_store_dirs(base)
    folder = profile_dir(profile.profile_id, base)
    os.makedirs(folder, exist_ok=True)
    atomic_write_json(profile_path(profile.profile_id, base), profile_to_dict(profile))
    return profile


def load_profile(profile_id, base=None):
    payload = load_json(profile_path(profile_id, base))
    if payload is None:
        return None
    profile = profile_from_dict(payload)
    if not profile.profile_id:
        profile.profile_id = profile_id
    return profile


def list_profiles(base=None, include_archived=False):
    ensure_store_dirs(base)
    root = jobs_root(base)
    found = []
    for name in sorted(os.listdir(root)):
        folder = os.path.join(root, name)
        if not os.path.isdir(folder):
            continue
        profile = load_profile(name, base)
        if profile is None:
            continue
        if profile.archived and not include_archived:
            continue
        found.append(profile)
    return found


def save_posting(profile_id, text, base=None):
    body = (text or "")[:POSTING_CHAR_CAP]
    atomic_write_text(posting_path(profile_id, base), body)
    return body


def load_posting(profile_id, base=None):
    path = posting_path(profile_id, base)
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()[:POSTING_CHAR_CAP]
    except OSError:
        return ""


def freeze_session_snapshot(session_dir, profile):
    """Write an immutable compact profile into a live session folder."""
    os.makedirs(session_dir, exist_ok=True)
    atomic_write_json(os.path.join(session_dir, "session.json"), compact_profile(profile))


def load_session_snapshot(session_dir):
    payload = load_json(os.path.join(session_dir, "session.json"))
    if payload is None:
        return None
    return profile_from_dict(payload)


def archive_profile(profile_id, base=None):
    profile = load_profile(profile_id, base)
    if profile is None:
        return None
    profile.archived = True
    return save_profile(profile, base)


def delete_profile(profile_id, base=None):
    folder = profile_dir(profile_id, base)
    if not os.path.isdir(folder):
        return False
    shutil.rmtree(folder)
    return True


def migrate_legacy_config(config, base=None):
    """Create a workspace from last_session fields when profile_id is missing."""
    profile_id = getattr(config, "profile_id", "") or ""
    if profile_id:
        existing = load_profile(profile_id, base)
        if existing is not None:
            return existing
    if not (
        getattr(config, "company", "")
        or getattr(config, "title", "")
        or getattr(config, "job_description", "")
        or getattr(config, "job_url", "")
    ):
        return None
    profile = profile_from_session(config)
    save_profile(profile, base)
    if profile.job_description:
        save_posting(profile.profile_id, profile.job_description, base)
    config.profile_id = profile.profile_id
    return profile


def ensure_profile_for_session(config, base=None):
    """Upsert live setup fields while preserving research and session history."""
    candidate = profile_from_session(config)
    existing = load_profile(getattr(config, "profile_id", "") or "", base)
    if existing is not None:
        candidate.profile_id = existing.profile_id
        candidate.created_at = existing.created_at
        candidate.event = existing.event
        candidate.practice_defaults = existing.practice_defaults
        candidate.session_summaries = existing.session_summaries
        candidate.research_status = existing.research_status
    save_profile(candidate, base)
    if candidate.job_description:
        save_posting(candidate.profile_id, candidate.job_description, base)
    config.profile_id = candidate.profile_id
    return candidate


def append_session_summary(profile_id, summary, base=None):
    profile = load_profile(profile_id, base)
    if profile is None:
        return None
    rows = list(profile.session_summaries or [])
    rows.append(dict(summary or {}))
    profile.session_summaries = rows[-40:]
    return save_profile(profile, base)


def is_reserved_session_name(name):
    return (name or "") in RESERVED_SESSION_NAMES


def list_session_dirs(base=None):
    """Live session folders, skipping jobs/, auth/, and last_session.json."""
    root = base or session_config.SESSIONS_DIR
    if not os.path.isdir(root):
        return []
    found = []
    for name in sorted(os.listdir(root)):
        if is_reserved_session_name(name):
            continue
        path = os.path.join(root, name)
        if os.path.isdir(path):
            found.append(path)
    return found
