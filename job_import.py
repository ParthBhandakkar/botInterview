"""job_import.py — Paste a job URL, fill company / title / description."""

import json
import re
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError

from url_safety import UrlSafetyError, safe_fetch

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
EXTRACT_PROMPT = """Extract the job posting as JSON with keys company, title, description.
Use empty strings if a field is missing. Description is plain text, no HTML.
JSON only."""


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1
        if tag in ("p", "br", "div", "li", "h1", "h2", "h3", "tr"):
            self.parts.append("\n")

    def handle_data(self, data):
        if self._skip:
            return
        text = " ".join((data or "").split())
        if text:
            self.parts.append(text + " ")


def html_to_text(html):
    parser = _TextExtractor()
    try:
        parser.feed(html or "")
    except Exception:
        return re.sub(r"<[^>]+>", " ", html or "")
    return re.sub(r"\n{3,}", "\n\n", "".join(parser.parts)).strip()


def fetch_job_page(url, timeout=12, fetch_fn=None, return_metadata=False):
    """Return page text from a public HTTP(S) URL. Raises UrlSafetyError on SSRF."""
    getter = fetch_fn or safe_fetch
    canonical, raw, content_type = getter(url, timeout=timeout)
    charset = "utf-8"
    if "charset=" in (content_type or "").lower():
        charset = content_type.split("charset=", 1)[1].split(";", 1)[0].strip() or "utf-8"
    html = raw.decode(charset, errors="replace")
    lowered = (content_type or "").lower()
    if "text/plain" in lowered or "application/json" in lowered:
        text = html
    else:
        text = html_to_text(html)
    return (text, canonical) if return_metadata else text


def parse_job_json(text):
    """Parse a JSON object with company/title/description from model output."""
    blob = (text or "").strip()
    if not blob:
        return {"company": "", "title": "", "description": ""}
    start = blob.find("{")
    end = blob.rfind("}")
    if start >= 0 and end > start:
        blob = blob[start : end + 1]
    try:
        data = json.loads(blob)
    except json.JSONDecodeError:
        return {"company": "", "title": "", "description": blob[:4000]}
    return {
        "company": str(data.get("company") or "").strip(),
        "title": str(data.get("title") or "").strip(),
        "description": str(data.get("description") or "").strip(),
    }


def extract_job_fields(page_text, complete_fn=None):
    """Turn scraped (or searched) text into company/title/description."""
    text = (page_text or "").strip()
    if not text:
        return {"company": "", "title": "", "description": ""}
    if complete_fn is None:
        return {"company": "", "title": "", "description": text[:4000]}
    clipped = text[:8000]
    raw = complete_fn(
        [
            {"role": "system", "content": EXTRACT_PROMPT},
            {"role": "user", "content": clipped},
        ]
    )
    parsed = parse_job_json(raw)
    if not parsed.get("description"):
        parsed["description"] = text[:4000]
    return parsed


def import_job_url(url, complete_fn=None, search_fn=None, fetch_fn=None):
    """Fetch a job link. If scrape is thin, search_fn(url) may supply more text."""
    page = ""
    canonical = url or ""
    try:
        page, canonical = fetch_job_page(
            url,
            fetch_fn=fetch_fn,
            return_metadata=True,
        )
    except UrlSafetyError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        page = ""
    if len(page) < 200 and search_fn is not None:
        extra = search_fn(url) or ""
        page = extra if len(extra) > len(page) else page
    fields = extract_job_fields(page, complete_fn=complete_fn)
    fields["job_url"] = canonical or url
    return fields
