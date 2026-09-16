"""job_workspace_ui.py — Workspace picker, research preflight, and mid-call review."""

import threading
import tkinter as tk
import webbrowser

from company_research import ResearchCancelled, run_research
from debrief_engine import generate_debrief
from debrief_window import show_debrief_window
from job_store import load_profile
from llm_engine import LLMEngine
from prep_engine import build_fit_pack, load_prep
from question_bank import attach_questions, generate_questions
from research_cache import load_research
from session_config import load_text_file
from stealth_overlay import harden_window

WHITE = "#ffffff"
FG = "#111827"
MUTED = "#6b7280"
ACCENT = "#111827"
SIDE = "#fafafa"

def workspace_label(profile):
    company = getattr(profile, "company", "") or "Untitled"
    title = getattr(profile, "title", "") or "role"
    return "{} — {}".format(company, title)


def workspace_rows(profiles):
    rows = []
    for profile in profiles or ():
        rows.append(
            {
                "id": profile.profile_id,
                "label": workspace_label(profile),
                "status": profile.research_status or "none",
                "archived": bool(profile.archived),
            }
        )
    return rows


def research_banner(research):
    data = research or {}
    sources = list(data.get("sources") or [])
    status = data.get("status") or "none"
    return {
        "status": status,
        "source_count": len(sources),
        "freshness": data.get("updated_at") or "never",
        "can_start": True,
        "partial": status in ("partial", "failed", "running", "none"),
        "message": "{} · {} sources · {}".format(status, len(sources), data.get("updated_at") or "not researched"),
    }


def session_history_rows(summaries):
    rows = []
    for item in summaries or ():
        rows.append(
            {
                "date": item.get("date") or item.get("started_at") or "",
                "kind": item.get("session_type") or "live",
                "trend": item.get("estimated_trend"),
                "debrief": item.get("debrief_status") or "",
            }
        )
    return rows


def workspace_tab_bodies(profile, research, prep):
    """Plain-text bodies for Brief / Fit / Questions / Stories / Sources / Sessions."""
    research = research or {}
    prep = prep or {}
    claims = research.get("claims") or []
    sources = research.get("sources") or []
    reqs = prep.get("requirements") or []
    questions = prep.get("questions") or []
    stories = prep.get("stories") or []
    sessions = session_history_rows(getattr(profile, "session_summaries", None) or [])
    brief = (research.get("brief_markdown") or "").strip() or "No brief yet. Review fields, then press Research."
    if claims and "Verified" not in brief:
        brief = brief + "\n\nVerified claims:\n" + "\n".join(
            "- {} [{}]".format(item.get("text") or "", ",".join(item.get("citation_ids") or []))
            for item in claims[:12]
        )
    fit = "\n".join(
        "- [{}] {} — {}".format(item.get("fit") or "?", item.get("text") or "", item.get("evidence") or "no resume line")
        for item in reqs
    ) or "No fit map yet."
    qtext = "\n".join(
        "- ({}) {}".format(item.get("scenario") or "general", item.get("text") or "")
        for item in questions[:24]
    ) or "No predicted questions yet."
    stars = "\n".join(
        "- {}: {}".format(item.get("title") or "Story", item.get("situation") or item.get("text") or "")
        for item in stories
    ) or "No STAR anchors yet."
    source_lines = "\n".join(
        "- {} — {}".format(item.get("title") or item.get("url") or "source", item.get("url") or "")
        for item in sources
    ) or "No sources yet."
    session_lines = "\n".join(
        "- {} · {} · trend {} · {}".format(
            item.get("date") or "?",
            item.get("kind") or "live",
            item.get("trend") if item.get("trend") is not None else "n/a",
            item.get("debrief") or "",
        )
        for item in sessions
    ) or "No sessions yet. Trends appear after two comparable live runs."
    return {
        "Brief": brief,
        "Fit": fit,
        "Questions": qtext,
        "Stories": stars,
        "Sources": source_lines,
        "Sessions": session_lines,
    }


def last_session_dir(profile):
    for item in reversed(getattr(profile, "session_summaries", None) or []):
        path = item.get("session_dir") or ""
        if path:
            return path
    return ""


def apply_profile_fields(config, profile):
    config.profile_id = profile.profile_id
    config.company = profile.company
    config.title = profile.title
    config.job_url = profile.job_url
    config.job_description = profile.job_description
    config.resume_path = profile.resume_path or config.resume_path
    config.document_paths = list(profile.document_paths or [])
    config.coding_language = profile.coding_language
    config.auto_screen_context = bool(profile.auto_screen_context)
    config.screen_target = profile.screen_target or "foreground"
    config.language = profile.language or config.language
    config.model = profile.model or config.model
    config.answer_length = profile.answer_length or config.answer_length
    config.practice_defaults = dict(profile.practice_defaults or {})
    return config


def build_workspace_bar(parent, state):
    row = tk.Frame(parent, bg=WHITE)
    row.pack(fill="x", pady=(0, 8))
    tk.Label(row, text="Job workspace", bg=WHITE, fg=FG, font=("Segoe UI", 9)).pack(anchor="w")
    picker = tk.OptionMenu(row, state["workspace_label"], *state["workspace_labels"])
    picker.configure(bg="#f4f4f5", relief="flat")
    picker.pack(fill="x")
    btns = tk.Frame(parent, bg=WHITE)
    btns.pack(fill="x", pady=(0, 8))
    tk.Button(btns, text="New", command=state["new_workspace"], relief="flat", bg="#e5e7eb").pack(side="left")
    tk.Button(btns, text="Archive", command=state["archive_workspace"], relief="flat").pack(side="left", padx=4)
    tk.Button(btns, text="Delete", command=state["delete_workspace"], relief="flat").pack(side="left")
    return row


def build_research_panel(parent, state):
    tk.Label(parent, text="Research", bg=WHITE, fg=FG, font=("Segoe UI", 11, "bold")).pack(anchor="w")
    tk.Label(
        parent,
        text="Review imported fields first. Research never blocks Start.",
        bg=WHITE,
        fg=MUTED,
        wraplength=480,
        justify="left",
    ).pack(anchor="w", pady=(0, 8))
    tk.Label(parent, textvariable=state["research_status"], bg=WHITE, fg=MUTED, wraplength=480, justify="left").pack(
        anchor="w"
    )
    row = tk.Frame(parent, bg=WHITE)
    row.pack(fill="x", pady=8)
    tk.Button(row, text="Research", command=state["do_research"], bg=ACCENT, fg=WHITE, relief="flat", padx=12).pack(
        side="left"
    )
    tk.Button(row, text="Cancel research", command=state["cancel_research"], relief="flat").pack(side="left", padx=6)
    tk.Label(parent, text="Sources", bg=WHITE, fg=FG).pack(anchor="w", pady=(8, 0))
    box = tk.Listbox(parent, height=8)
    box.pack(fill="both", expand=True)
    state["source_box"] = box

    def open_source(_event=None):
        index = box.curselection()
        if not index:
            return
        url = state["source_urls"][index[0]] if index[0] < len(state["source_urls"]) else ""
        if url:
            webbrowser.open(url)

    box.bind("<Double-Button-1>", open_source)
    return box


def show_workspace_window(parent, profile_id, read_only=True):
    """Hardened mid-call review. Tabs stay read-only during a live overlay."""
    win = tk.Toplevel(parent)
    win.title("Job workspace")
    win.configure(bg=WHITE)
    win.geometry("680x560+140+80")
    win.attributes("-topmost", True)
    try:
        win.update_idletasks()
        harden_window(win.winfo_id(), no_activate=False)
    except Exception:
        pass
    profile = load_profile(profile_id)
    research = load_research(profile_id) if profile else {}
    prep = load_prep(profile_id) if profile else {}
    banner = research_banner(research)
    tabs = workspace_tab_bodies(profile, research, prep)
    tk.Label(win, text=workspace_label(profile) if profile else "No workspace", bg=WHITE, fg=FG, font=("Segoe UI", 12, "bold")).pack(
        anchor="w", padx=16, pady=(16, 4)
    )
    tk.Label(win, text=banner["message"], bg=WHITE, fg=MUTED).pack(anchor="w", padx=16)
    bar = tk.Frame(win, bg=WHITE)
    bar.pack(fill="x", padx=16, pady=(8, 0))
    body = tk.Text(win, wrap="word", height=18, relief="flat", bg=SIDE)
    body.pack(fill="both", expand=True, padx=16, pady=8)

    def show_tab(name):
        body.configure(state="normal")
        body.delete("1.0", tk.END)
        body.insert("1.0", tabs.get(name) or "")
        if read_only:
            body.configure(state="disabled")

    for name in ("Brief", "Fit", "Questions", "Stories", "Sources", "Sessions"):
        tk.Button(bar, text=name, command=lambda n=name: show_tab(n), relief="flat", bg="#e5e7eb").pack(
            side="left", padx=2
        )
    show_tab("Brief")
    actions = tk.Frame(win, bg=WHITE)
    actions.pack(fill="x", padx=16, pady=8)
    session_dir = last_session_dir(profile) if profile is not None else ""
    if session_dir:

        def open_debrief():
            def generate(_path=None):
                payload = generate_debrief(session_dir, sleeper=lambda _s: None)
                show_debrief_window(parent, session_dir, payload=payload, on_generate=generate)

            show_debrief_window(parent, session_dir, on_generate=generate)

        tk.Button(
            actions,
            text="Generate / open debrief",
            command=open_debrief,
            relief="flat",
            bg="#e5e7eb",
        ).pack(side="left")
    tk.Button(actions, text="Close", command=win.destroy, relief="flat").pack(side="right")
    return win


def default_research_complete(messages, use_browser_search=False):
    engine = LLMEngine(on_status=print)
    return engine.complete_messages(
        messages,
        max_tokens=700,
        on_token=lambda _c: None,
        on_complete=lambda _t: None,
        use_browser_search=use_browser_search,
    )


def start_research_thread(profile, should_cancel, on_progress=None, on_done=None, complete_fn=None):
    """Off-thread Research + local prep. complete_fn is injected for tests."""

    def work():
        completer = complete_fn or default_research_complete
        try:
            resume = load_text_file(profile.resume_path)
            research = run_research(
                profile,
                complete_fn=completer,
                should_cancel=should_cancel,
                on_progress=on_progress,
                sleeper=lambda _s: None,
                resume_text=resume,
            )
            build_fit_pack(profile, resume, research=research)
            attach_questions(profile.profile_id, generate_questions(profile))
            if on_done:
                on_done(None)
        except ResearchCancelled as exc:
            if on_done:
                on_done(exc)
        except Exception as exc:
            if on_done:
                on_done(exc)

    thread = threading.Thread(target=work, daemon=True, name="JobResearch")
    thread.start()
    return thread
