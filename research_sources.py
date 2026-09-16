"""research_sources.py — Optional Tavily plus Groq browser-search fallback."""

import json
import os
from dataclasses import dataclass
from urllib.request import Request, urlopen

from url_safety import UrlSafetyError, assert_public_url

TAVILY_URL = "https://api.tavily.com/search"


@dataclass
class SearchHit:
    title: str = ""
    url: str = ""
    snippet: str = ""
    published_at: str = ""
    kind: str = "web"


def parse_tavily_payload(payload, max_results=5):
    hits = []
    for item in (payload or {}).get("results") or ():
        url = (item.get("url") or "").strip()
        try:
            assert_public_url(url, resolve=False)
        except (UrlSafetyError, ValueError, OSError):
            continue
        hits.append(
            SearchHit(
                title=str(item.get("title") or ""),
                url=url,
                snippet=str(item.get("content") or item.get("snippet") or ""),
                published_at=str(item.get("published_date") or ""),
                kind="web",
            )
        )
        if len(hits) >= max_results:
            break
    return hits


def parse_browser_hits(text, max_results=5):
    """Pull http(s) URLs and nearby sentences from Groq browser-search output."""
    hits = []
    body = text or ""
    for raw in body.split():
        token = raw.strip("()[].,;\"'")
        if not token.startswith("http"):
            continue
        try:
            assert_public_url(token, resolve=False)
        except (UrlSafetyError, ValueError, OSError):
            continue
        snippet = body[max(0, body.find(token) - 80) : body.find(token) + 180]
        hits.append(SearchHit(title=token, url=token, snippet=snippet.strip(), kind="web"))
        if len(hits) >= max_results:
            break
    if not hits and body.strip():
        hits.append(SearchHit(title="browser search", url="", snippet=body.strip()[:500], kind="web"))
    return hits


class TavilySearchProvider:
    def __init__(self, api_key=None, post_fn=None):
        self.api_key = api_key if api_key is not None else os.getenv("TAVILY_API_KEY", "")
        self.post_fn = post_fn

    def available(self):
        return bool(self.api_key)

    def search(self, query, max_results=5, freshness=None):
        if not self.api_key:
            return []
        payload = {
            "api_key": self.api_key,
            "query": query,
            "max_results": max_results,
            "search_depth": "basic",
        }
        if freshness:
            payload["days"] = 1 if freshness == "day" else 7
        if self.post_fn:
            data = self.post_fn(TAVILY_URL, payload)
        else:
            data = _post_json(TAVILY_URL, payload)
        return parse_tavily_payload(data, max_results=max_results)


class GroqBrowserSearchProvider:
    def __init__(self, complete_fn=None):
        self.complete_fn = complete_fn

    def available(self):
        return self.complete_fn is not None

    def search(self, query, max_results=5, freshness=None):
        if self.complete_fn is None:
            return []
        prompt = "Search the public web and cite sources for: {}".format(query)
        if freshness:
            prompt += " Prefer {}-fresh results.".format(freshness)
        messages = [{"role": "user", "content": prompt}]
        try:
            text = self.complete_fn(messages, use_browser_search=True)
        except TypeError:
            text = self.complete_fn(messages)
        return parse_browser_hits(text or "", max_results=max_results)


def _post_json(url, payload, timeout=12):
    raw = json.dumps(payload).encode("utf-8")
    request = Request(url, data=raw, headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=timeout) as response:
        body = response.read().decode("utf-8", errors="replace")
    return json.loads(body)


def pick_providers(tavily=None, groq=None):
    """Prefer Tavily when keyed; always keep Groq as fallback."""
    ordered = []
    if tavily is not None and tavily.available():
        ordered.append(tavily)
    if groq is not None and groq.available():
        ordered.append(groq)
    return ordered
