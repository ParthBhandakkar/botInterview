"""session_dialog.py — Create Session window setup, steps, and actions."""

import threading
import tkinter as tk

from calendar_dialog import show_calendar_dialog
from job_import_service import import_job_with_llm
from job_profile import profile_from_session
from job_store import archive_profile, delete_profile, list_profiles, load_profile, save_posting, save_profile
from job_workspace_ui import (
    apply_profile_fields,
    build_research_panel,
    build_workspace_bar,
    research_banner,
    start_research_thread,
    workspace_label,
)
from research_cache import load_research
from session_config import SessionConfig, list_resume_paths
from session_dialog_steps import build_details, build_prefs, docs_label, lang_choices, paint_mode

BG = "#f4f4f5"
SIDE = "#fafafa"
FG = "#111827"
MUTED = "#6b7280"
ACCENT = "#111827"
WHITE = "#ffffff"
_docs_label = docs_label


def show_session_dialog(parent, config, on_import_job=None):
    """Setup window: workspace, review fields, optional Research, then Start."""
    result = {"action": None, "config": config}
    win = parent
    win.title("Create Session")
    win.configure(bg=BG)
    win.geometry("900x680+100+50")
    win.attributes("-topmost", True)
    win.deiconify()
    win.lift()
    win.focus_force()

    profiles = list_profiles()
    labels = [workspace_label(item) for item in profiles] or ["New workspace"]
    current_label = labels[0]
    if config.profile_id:
        for item in profiles:
            if item.profile_id == config.profile_id:
                current_label = workspace_label(item)
    values, lang_map = lang_choices()
    state = {
        "win": win,
        "mode": tk.StringVar(value=config.mode or "interview"),
        "company": tk.StringVar(value=config.company),
        "title": tk.StringVar(value=config.title),
        "job_url": tk.StringVar(value=getattr(config, "job_url", "") or ""),
        "language": tk.StringVar(value=config.language or "en"),
        "model": tk.StringVar(value=config.model),
        "length": tk.StringVar(value=config.answer_length or "medium"),
        "auto": tk.BooleanVar(value=bool(config.auto_answer)),
        "save_tr": tk.BooleanVar(value=bool(getattr(config, "save_transcript", True))),
        "self_mic": tk.BooleanVar(value=bool(getattr(config, "transcribe_self", False))),
        "auto_screen": tk.BooleanVar(value=bool(getattr(config, "auto_screen_context", False))),
        "screen_target": tk.StringVar(value=getattr(config, "screen_target", "foreground") or "foreground"),
        "coding": tk.StringVar(value=getattr(config, "coding_language", "") or "Python"),
        "resume": tk.StringVar(value=config.resume_path or ""),
        "workspace_label": tk.StringVar(value=current_label),
        "workspace_labels": labels,
        "research_status": tk.StringVar(value="Review fields, then press Research."),
        "status": tk.StringVar(value=""),
        "docs": list(config.document_paths or []),
        "source_urls": [],
        "profile_id": config.profile_id or "",
        "cancel_research": {"flag": False},
        "lang_map": lang_map,
    }
    resumes = list_resume_paths()
    if state["resume"].get() and state["resume"].get() not in resumes:
        resumes = [state["resume"].get()] + resumes
    state["resumes"] = resumes
    state["lang_label"] = tk.StringVar(
        value=next((key for key, code in lang_map.items() if code == state["language"].get()), values[0])
    )

    left = tk.Frame(win, bg=SIDE, width=228)
    left.pack(side="left", fill="y")
    left.pack_propagate(False)
    tk.Label(left, text="Create Session", bg=SIDE, fg=FG, font=("Segoe UI", 16, "bold")).pack(
        anchor="w", padx=20, pady=(20, 6)
    )
    tk.Label(
        left,
        text="Reusable workspace. Import, review, Research, then Start anyway if needed.",
        bg=SIDE,
        fg=MUTED,
        wraplength=188,
        justify="left",
        font=("Segoe UI", 9),
    ).pack(anchor="w", padx=20)

    body = tk.Frame(win, bg=WHITE)
    body.pack(side="right", expand=True, fill="both")
    details = tk.Frame(body, bg=WHITE)
    research = tk.Frame(body, bg=WHITE)
    prefs = tk.Frame(body, bg=WHITE)
    job_box = tk.Text(details, height=6, wrap="word", bg="#fafafa", relief="flat", font=("Segoe UI", 10))
    job_box.insert("1.0", config.job_description or "")
    state["job_box"] = job_box
    instr = tk.Text(prefs, height=5, wrap="word", bg="#fafafa", relief="flat", font=("Segoe UI", 10))
    instr.insert("1.0", getattr(config, "instructions", "") or "")
    state["instr"] = instr
    step = tk.IntVar(value=1)

    def show_step():
        details.pack_forget()
        research.pack_forget()
        prefs.pack_forget()
        if step.get() == 1:
            details.pack(expand=True, fill="both", padx=24, pady=18)
        elif step.get() == 2:
            research.pack(expand=True, fill="both", padx=24, pady=18)
        else:
            prefs.pack(expand=True, fill="both", padx=24, pady=18)

    def snapshot():
        lang_code = state["lang_map"].get(state["lang_label"].get(), state["language"].get())
        return SessionConfig(
            mode=state["mode"].get(),
            company=state["company"].get().strip(),
            title=state["title"].get().strip(),
            job_description=job_box.get("1.0", tk.END).strip(),
            resume_path=state["resume"].get().strip(),
            document_paths=list(state["docs"]),
            language=lang_code,
            model=state["model"].get(),
            answer_length=state["length"].get(),
            auto_answer=bool(state["auto"].get()),
            instructions=instr.get("1.0", tk.END).strip(),
            save_transcript=bool(state["save_tr"].get()),
            transcribe_self=bool(state["self_mic"].get()),
            hotkeys=dict(config.hotkeys),
            profile_id=state["profile_id"],
            job_url=state["job_url"].get().strip(),
            coding_language=state["coding"].get(),
            auto_screen_context=bool(state["auto_screen"].get()),
            screen_target=state["screen_target"].get() or "foreground",
            practice_defaults=dict(getattr(config, "practice_defaults", None) or {}),
        )

    def persist_workspace():
        cfg = snapshot()
        profile = profile_from_session(cfg)
        if state["profile_id"]:
            profile.profile_id = state["profile_id"]
        save_profile(profile)
        if profile.job_description:
            save_posting(profile.profile_id, profile.job_description)
        state["profile_id"] = profile.profile_id
        return profile

    def apply_fields(fields):
        if fields.get("company"):
            state["company"].set(fields["company"])
        if fields.get("title"):
            state["title"].set(fields["title"])
        if fields.get("description"):
            job_box.delete("1.0", tk.END)
            job_box.insert("1.0", fields["description"])
        if fields.get("job_url"):
            state["job_url"].set(fields["job_url"])
        state["status"].set("Imported. Edit anything that looks wrong, then Research.")

    def do_import():
        url = state["job_url"].get().strip()
        if not url:
            state["status"].set("Paste a URL first.")
            return
        state["status"].set("Importing job post...")

        def work():
            try:
                fields = (on_import_job or import_job_with_llm)(url)
                win.after(0, lambda: apply_fields(fields or {}))
            except Exception as exc:
                win.after(0, lambda: state["status"].set("Import failed: {}".format(exc)))

        threading.Thread(target=work, daemon=True, name="JobImport").start()

    def do_calendar():
        event = show_calendar_dialog(win)
        if not event:
            return
        if event.get("summary") and not state["company"].get():
            state["company"].set(event.get("summary") or "")
        state["status"].set("Calendar event copied. Names stay local unless you opt in.")
        persist_workspace()
        profile = load_profile(state["profile_id"])
        if profile is not None:
            profile.event = event
            save_profile(profile)

    def refresh_sources():
        profile = load_profile(state["profile_id"]) if state["profile_id"] else None
        research = load_research(profile.profile_id) if profile is not None else {}
        banner = research_banner(research)
        state["research_status"].set(banner["message"])
        box = state.get("source_box")
        if box is None:
            return
        box.delete(0, tk.END)
        state["source_urls"] = []
        for source in research.get("sources") or ():
            box.insert(tk.END, source.get("title") or source.get("url") or "(source)")
            state["source_urls"].append(source.get("url") or "")

    def do_research():
        profile = persist_workspace()
        state["cancel_research"]["flag"] = False
        state["research_status"].set("Research running...")

        def done(exc):
            if exc is None:
                state["research_status"].set("Research saved. Start anyway is always available.")
            else:
                state["research_status"].set("Research: {}".format(exc))
            refresh_sources()

        start_research_thread(
            profile,
            should_cancel=lambda: state["cancel_research"]["flag"],
            on_progress=lambda msg: win.after(0, lambda m=msg: state["research_status"].set(m)),
            on_done=lambda exc: win.after(0, lambda e=exc: done(e)),
        )

    def cancel_research():
        state["cancel_research"]["flag"] = True
        state["research_status"].set("Cancelling...")

    def load_workspace(*_args):
        wanted = state["workspace_label"].get()
        for profile in list_profiles():
            if workspace_label(profile) == wanted:
                apply_profile_fields(config, profile)
                state["profile_id"] = profile.profile_id
                state["company"].set(profile.company)
                state["title"].set(profile.title)
                state["job_url"].set(profile.job_url)
                job_box.delete("1.0", tk.END)
                job_box.insert("1.0", profile.job_description or "")
                refresh_sources()
                return

    def new_workspace():
        state["profile_id"] = ""
        state["company"].set("")
        state["title"].set("")
        state["job_url"].set("")
        job_box.delete("1.0", tk.END)
        state["workspace_label"].set("New workspace")
        state["research_status"].set("New workspace. Import a job, review, then Research.")

    def archive_workspace():
        if state["profile_id"]:
            archive_profile(state["profile_id"])
            state["status"].set("Workspace archived.")

    def delete_workspace():
        if state["profile_id"]:
            delete_profile(state["profile_id"])
            new_workspace()
            state["status"].set("Workspace deleted.")

    state.update(
        {
            "do_import": do_import,
            "do_calendar": do_calendar,
            "do_research": do_research,
            "cancel_research": cancel_research,
            "new_workspace": new_workspace,
            "archive_workspace": archive_workspace,
            "delete_workspace": delete_workspace,
        }
    )
    build_workspace_bar(details, state)
    mode_row = tk.Frame(details, bg=WHITE)
    mode_row.pack(fill="x", pady=(0, 10))
    interview_btn = tk.Button(mode_row, text="Interview", relief="flat", padx=16, pady=6, font=("Segoe UI", 9, "bold"))
    regular_btn = tk.Button(mode_row, text="Regular", relief="flat", padx=16, pady=6, font=("Segoe UI", 9, "bold"))
    interview_btn.configure(command=lambda: (state["mode"].set("interview"), paint_mode(state["mode"], interview_btn, regular_btn)))
    regular_btn.configure(command=lambda: (state["mode"].set("regular"), paint_mode(state["mode"], interview_btn, regular_btn)))
    interview_btn.pack(side="left")
    regular_btn.pack(side="left", padx=(8, 0))
    paint_mode(state["mode"], interview_btn, regular_btn)
    build_details(details, state)
    build_research_panel(research, state)
    build_prefs(prefs, state)
    state["workspace_label"].trace_add("write", load_workspace)

    def finish(action):
        result["action"] = action
        try:
            cfg = snapshot()
            if action != "cancel":
                persist_workspace()
                cfg.profile_id = state["profile_id"]
            result["config"] = cfg
        except Exception:
            result["config"] = config
        win.quit()

    tk.Button(left, text="Practice with avatar", command=lambda: finish("mock"), bg="#e5e7eb", fg=FG, relief="flat", pady=8).pack(
        side="bottom", padx=20, pady=16, fill="x"
    )
    btns = tk.Frame(win, bg=BG)
    btns.pack(side="bottom", fill="x", padx=16, pady=12)
    tk.Button(btns, text="Cancel", command=lambda: finish("cancel"), bg=BG, fg=MUTED, relief="flat").pack(side="left")
    tk.Button(btns, text="Start overlay", command=lambda: finish("start"), bg=ACCENT, fg=WHITE, relief="flat", padx=16, pady=6).pack(
        side="right"
    )
    tk.Button(btns, text="Start anyway", command=lambda: finish("start"), bg="#e5e7eb", fg=FG, relief="flat", padx=12).pack(
        side="right", padx=6
    )
    tk.Button(btns, text="Next", command=lambda: (step.set(min(3, step.get() + 1)), show_step()), relief="flat").pack(
        side="right", padx=4
    )
    tk.Button(btns, text="Back", command=lambda: (step.set(max(1, step.get() - 1)), show_step()), relief="flat").pack(
        side="right", padx=4
    )
    show_step()
    refresh_sources()
    win.protocol("WM_DELETE_WINDOW", lambda: finish("cancel"))
    win.mainloop()
    action = result["action"]
    if action in (None, "cancel"):
        return None, None
    return action, result["config"]
