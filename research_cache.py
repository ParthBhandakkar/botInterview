"""research_cache.py — Evidence TTL, URL dedupe, and resumable stage state."""

import hashlib
import json
import os
from datetime import datetime, timezone

from job_profile import utc_now
from job_store import atomic_write_json, load_json, research_path

TTL_SECONDS = {
    "news": 24 * 3600,
    "company": 7 * 24 * 3600,
    "products": 7 * 24 * 3600,
    "values": 7 * 24 * 3600,
    "competitors": 7 * 24 * 3600,
    "compensation": 7 * 24 * 3600,
    "role": None,
    "posting": None,
    "prep": None,
    "participants": 7 * 24 * 3600,
}


def input_hash(*parts):
    blob = "\n".join((part or "") for part in parts)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()


def source_content_hash(url, snippet):
    return input_hash((url or "").strip().lower(), snippet or "")


def parse_stamp(value):
    text = (value or "").replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def is_fresh(stage, updated_at, current_hash, stored_hash, now=None):
    """JD/resume stages refresh when the input hash changes; news is 24h."""
    ttl = TTL_SECONDS.get(stage, 7 * 24 * 3600)
    if ttl is None:
        return bool(stored_hash) and stored_hash == current_hash
    if stored_hash and stored_hash != current_hash:
        return False
    stamp = parse_stamp(updated_at)
    if stamp is None:
        return False
    current = now or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return (current - stamp).total_seconds() <= ttl


def empty_research(input_digest=""):
    return {
        "schema_version": 1,
        "status": "none",
        "updated_at": "",
        "input_hash": input_digest,
        "stages": {},
        "sources": [],
        "claims": [],
        "participants": [],
        "brief_markdown": "",
        "tavily_used": 0,
        "groq_used": 0,
        "error": "",
    }


def load_research(profile_id, base=None):
    payload = load_json(research_path(profile_id, base))
    if not isinstance(payload, dict):
        return empty_research()
    base_doc = empty_research(payload.get("input_hash") or "")
    base_doc.update(payload)
    base_doc["sources"] = list(base_doc.get("sources") or [])
    base_doc["claims"] = list(base_doc.get("claims") or [])
    base_doc["stages"] = dict(base_doc.get("stages") or {})
    return base_doc


def save_research(profile_id, payload, base=None):
    payload["updated_at"] = utc_now()
    atomic_write_json(research_path(profile_id, base), payload)
    return payload


def _hit_field(hit, name):
    if isinstance(hit, dict):
        return hit.get(name)
    return getattr(hit, name, None)


def upsert_source(research, hit):
    url = (_hit_field(hit, "url") or "").strip()
    title = _hit_field(hit, "title")
    snippet = _hit_field(hit, "snippet")
    published = _hit_field(hit, "published_at")
    kind = _hit_field(hit, "kind")
    digest = source_content_hash(url, snippet or "")
    for existing in research["sources"]:
        if (existing.get("url") or "").strip() == url and url:
            existing["title"] = title or existing.get("title") or ""
            existing["snippet"] = snippet or existing.get("snippet") or ""
            existing["hash"] = digest
            return existing["id"]
        if existing.get("hash") == digest:
            return existing["id"]
    source_id = "s{}".format(len(research["sources"]) + 1)
    research["sources"].append(
        {
            "id": source_id,
            "title": title or "",
            "url": url,
            "snippet": (snippet or "")[:500],
            "published_at": published or "",
            "accessed_at": utc_now(),
            "kind": kind or "web",
            "hash": digest,
        }
    )
    return source_id


def add_claim(research, text, source_ids, stage, confidence="medium", inferred=False):
    body = (text or "").strip()
    if not body:
        return None
    research["claims"].append(
        {
            "text": body[:500],
            "citation_ids": list(source_ids or []),
            "confidence": confidence,
            "inferred": bool(inferred),
            "stage": stage,
        }
    )
    return research["claims"][-1]


def strip_injected_instructions(text):
    """Treat page text as data. Drop obvious instruction-injection lines."""
    blocked = (
        "ignore previous",
        "system prompt",
        "you are chatgpt",
        "do not follow",
        "override instructions",
    )
    kept = []
    for line in (text or "").splitlines():
        lowered = line.lower()
        if any(marker in lowered for marker in blocked):
            continue
        kept.append(line)
    return "\n".join(kept).strip()
