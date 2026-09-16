"""company_research.py — Staged, cited company/role/participant dossier."""

import json
import time

from job_profile import utc_now
from job_store import load_posting, save_profile
from research_cache import (
    add_claim,
    empty_research,
    input_hash,
    is_fresh,
    load_research,
    save_research,
    strip_injected_instructions,
    upsert_source,
)
from research_prompts import STAGE_ORDER, WEB_STAGES, query_for, synthesis_messages
from research_sources import GroqBrowserSearchProvider, SearchHit, TavilySearchProvider, pick_providers

TAVILY_BUDGET = 6
GROQ_SEARCH_BUDGET = 2
GROQ_SYNTH_BUDGET = 2
GROQ_ONLY_SYNTH = 1
GROQ_SPACING_S = 8


def _call_complete(complete_fn, messages, use_browser_search=False):
    try:
        return complete_fn(messages, use_browser_search=use_browser_search)
    except TypeError:
        return complete_fn(messages)


def posting_hits(profile, posting_text):
    text = strip_injected_instructions(posting_text or profile.job_description or "")
    if not text:
        return []
    return [
        SearchHit(
            title="Job posting snapshot",
            url=profile.job_url or "",
            snippet=text[:1500],
            kind="posting",
        )
    ]


def claims_from_hits(research, hits, stage, inferred=False):
    for hit in hits:
        source_id = upsert_source(research, hit)
        snippet = strip_injected_instructions(hit.snippet or hit.title or "")
        if not snippet:
            continue
        add_claim(
            research,
            snippet.split("\n")[0][:400],
            [source_id] if source_id else [],
            stage,
            confidence="medium" if hit.url else "low",
            inferred=inferred,
        )


def parse_synth_json(raw):
    blob = (raw or "").strip()
    start = blob.find("{")
    end = blob.rfind("}")
    if start < 0 or end <= start:
        return {"claims": [], "brief_markdown": ""}
    try:
        data = json.loads(blob[start : end + 1])
    except json.JSONDecodeError:
        return {"claims": [], "brief_markdown": blob[:1000]}
    return {
        "claims": list(data.get("claims") or []),
        "brief_markdown": str(data.get("brief_markdown") or ""),
    }


def retry_after_seconds(exc, default=8):
    text = str(exc)
    marker = "retry-after"
    lowered = text.lower()
    if marker in lowered:
        try:
            return max(1, int(float(text[lowered.find(marker) + len(marker) :].split()[0].strip(":"))))
        except (TypeError, ValueError, IndexError):
            return default
    return default


def _wait_groq(state, sleeper):
    last = state.get("last_groq") or 0
    gap = GROQ_SPACING_S - (time.time() - last)
    if gap > 0:
        sleeper(gap)


class ResearchCancelled(Exception):
    pass


def run_research(
    profile,
    providers=None,
    complete_fn=None,
    should_cancel=None,
    on_progress=None,
    sleeper=None,
    now=None,
    base=None,
    resume_text="",
):
    """Staged research. Partial results are saved on 413/429/cancel."""
    sleeper = sleeper or time.sleep
    digest = input_hash(profile.company, profile.title, profile.job_url, profile.job_description, resume_text)
    research = load_research(profile.profile_id, base)
    if research.get("input_hash") != digest:
        kept_status = research.get("status") if research.get("sources") else "none"
        research = empty_research(digest)
        research["status"] = "running" if kept_status else "running"
    else:
        research["status"] = "running"
    research["input_hash"] = digest
    tavily = None
    groq = None
    if providers:
        for item in providers:
            if isinstance(item, TavilySearchProvider) or item.__class__.__name__ == "TavilySearchProvider":
                tavily = item
            elif isinstance(item, GroqBrowserSearchProvider) or item.__class__.__name__ == "GroqBrowserSearchProvider":
                groq = item
    else:
        tavily = TavilySearchProvider()
        groq = GroqBrowserSearchProvider(complete_fn=complete_fn)
        providers = pick_providers(tavily, groq)
    state = {"last_groq": 0.0, "tavily": research.get("tavily_used") or 0, "groq": research.get("groq_used") or 0}

    def progress(message):
        if on_progress:
            on_progress(message)

    def cancelled():
        if should_cancel and should_cancel():
            research["status"] = "partial"
            save_research(profile.profile_id, research, base)
            raise ResearchCancelled("cancelled")

    posting = load_posting(profile.profile_id, base) or profile.job_description
    if not is_fresh("posting", (research.get("stages") or {}).get("posting", {}).get("updated_at"), digest, research.get("input_hash"), now=now):
        progress("Reading posting")
        claims_from_hits(research, posting_hits(profile, posting), "posting")
        research.setdefault("stages", {})["posting"] = {"status": "complete", "updated_at": utc_now()}

    domain = ""
    if profile.job_url and "://" in profile.job_url:
        domain = profile.job_url.split("://", 1)[1].split("/", 1)[0]

    groq_only = tavily is None or not tavily.available()
    web_budget = GROQ_SEARCH_BUDGET if groq_only else TAVILY_BUDGET
    synth_budget = GROQ_ONLY_SYNTH if groq_only else GROQ_SYNTH_BUDGET

    def search_stage(stage, query):
        cancelled()
        hits = []
        if not groq_only and tavily and tavily.available() and state["tavily"] < TAVILY_BUDGET:
            try:
                hits = tavily.search(query, max_results=5, freshness="day" if stage == "news" else None)
                state["tavily"] += 1
            except Exception as exc:
                research["error"] = str(exc)
        if not hits and groq and groq.available() and state["groq"] < (GROQ_SEARCH_BUDGET if groq_only else 1):
            _wait_groq(state, sleeper)
            try:
                hits = groq.search(query, max_results=5, freshness="day" if stage == "news" else None)
                state["groq"] += 1
                state["last_groq"] = time.time()
            except Exception as exc:
                wait = retry_after_seconds(exc)
                research["error"] = str(exc)
                sleeper(wait)
        return hits

    used_web = 0
    for stage in WEB_STAGES:
        cancelled()
        stage_meta = (research.get("stages") or {}).get(stage) or {}
        if is_fresh(stage, stage_meta.get("updated_at"), digest, research.get("input_hash"), now=now) and stage_meta.get("status") == "complete":
            continue
        if used_web >= web_budget:
            research.setdefault("stages", {})[stage] = {"status": "skipped", "updated_at": utc_now()}
            continue
        progress("Researching {}".format(stage))
        query = query_for(stage, profile.company, title=profile.title, domain=domain)
        hits = search_stage(stage, query)
        used_web += 1
        claims_from_hits(research, hits, stage, inferred=stage in ("compensation",))
        research.setdefault("stages", {})[stage] = {
            "status": "complete" if hits else "unknown",
            "updated_at": utc_now(),
        }

    cancelled()
    progress("Role signals from posting")
    claims_from_hits(research, posting_hits(profile, posting), "role", inferred=True)
    research.setdefault("stages", {})["role"] = {"status": "complete", "updated_at": utc_now()}

    names = list((profile.event or {}).get("researched_names") or [])
    leftover = max(0, TAVILY_BUDGET - state["tavily"]) if not groq_only else 0
    for name in names[: leftover or 0]:
        cancelled()
        progress("Public background for {}".format(name))
        hits = search_stage("participants", query_for("participants", profile.company, name=name))
        claims_from_hits(research, hits, "participants", inferred=True)
    research.setdefault("stages", {})["participants"] = {
        "status": "complete" if names else "skipped",
        "updated_at": utc_now(),
    }

    if complete_fn and synth_budget:
        evidence = json.dumps({"sources": research["sources"][-12:], "claims": research["claims"][-20:]}, ensure_ascii=True)
        try:
            _wait_groq(state, sleeper)
            raw = _call_complete(complete_fn, synthesis_messages("dossier", evidence), use_browser_search=False)
            parsed = parse_synth_json(raw)
            for claim in parsed["claims"]:
                add_claim(
                    research,
                    claim.get("text") or "",
                    claim.get("source_ids") or [],
                    "synthesis",
                    confidence=claim.get("confidence") or "medium",
                    inferred=bool(claim.get("inferred")),
                )
            if parsed["brief_markdown"]:
                research["brief_markdown"] = parsed["brief_markdown"]
            state["last_groq"] = time.time()
        except Exception as exc:
            research["error"] = str(exc)
            sleeper(retry_after_seconds(exc))

    if not research.get("brief_markdown"):
        research["brief_markdown"] = render_brief(profile, research)
    research["tavily_used"] = state["tavily"]
    research["groq_used"] = state["groq"]
    research["status"] = "partial" if research.get("error") else "complete"
    save_research(profile.profile_id, research, base)
    profile.research_status = research["status"]
    save_profile(profile, base)
    return research


def render_brief(profile, research):
    lines = [
        "# {} — {}".format(profile.company or "Company", profile.title or "Role"),
        "",
        "Status: {}. Sources: {}.".format(research.get("status") or "none", len(research.get("sources") or [])),
        "",
    ]
    by_stage = {}
    for claim in research.get("claims") or ():
        by_stage.setdefault(claim.get("stage") or "other", []).append(claim)
    for stage in STAGE_ORDER + ("synthesis",):
        items = by_stage.get(stage) or []
        if not items:
            continue
        lines.append("## {}".format(stage.replace("_", " ").title()))
        for claim in items[:8]:
            cites = ", ".join(claim.get("citation_ids") or []) or "none"
            flag = " (inferred)" if claim.get("inferred") else ""
            lines.append("- {}{} [{}]".format(claim.get("text") or "unknown", flag, cites))
        lines.append("")
    if not [line for line in lines if line.startswith("- ")]:
        lines.append("No verified facts yet. Fields remain unknown until sources are gathered.")
    return "\n".join(lines)


def confidence_for_stage(research, stage):
    items = [claim for claim in research.get("claims") or () if claim.get("stage") == stage]
    if not items:
        return "unknown"
    cited = [claim for claim in items if claim.get("citation_ids")]
    if len(cited) >= 2:
        return "high"
    if cited:
        return "medium"
    return "low"
