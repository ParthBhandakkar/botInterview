"""session_dialog_steps.py — Details and Preferences frames for Create Session."""

import os
import tkinter as tk
from tkinter import filedialog

from session_config import CODING_LANGUAGES, DOCUMENTS_DIR, LANGUAGES, SESSION_MODELS

BG = "#f4f4f5"
FG = "#111827"
MUTED = "#6b7280"
ACCENT = "#111827"
WHITE = "#ffffff"


def docs_label(paths):
    if not paths:
        return "Drop documents here  (click to choose)"
    names = [os.path.basename(path) for path in paths]
    return "{} file(s): {}".format(len(names), ", ".join(names[:3]))


def lang_choices():
    values = ["{} — {}".format(code, name) for code, name in LANGUAGES]
    mapping = {"{} — {}".format(code, name): code for code, name in LANGUAGES}
    return values, mapping


def paint_mode(mode, interview_btn, regular_btn):
    if mode.get() == "interview":
        interview_btn.configure(bg=ACCENT, fg=WHITE)
        regular_btn.configure(bg="#e5e7eb", fg=FG)
    else:
        interview_btn.configure(bg="#e5e7eb", fg=FG)
        regular_btn.configure(bg=ACCENT, fg=WHITE)


def build_details(parent, state):
    """Company, role, JD, resume, and documents. Research lives in the workspace panel."""
    tk.Label(parent, text="Paste a job link", bg=WHITE, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w")
    url_row = tk.Frame(parent, bg=WHITE)
    url_row.pack(fill="x", pady=4)
    tk.Entry(url_row, textvariable=state["job_url"], relief="flat", bg="#f4f4f5", font=("Segoe UI", 10)).pack(
        side="left", fill="x", expand=True, ipady=6, padx=(0, 8)
    )
    tk.Button(url_row, text="Import", command=state["do_import"], bg=ACCENT, fg=WHITE, relief="flat", padx=12, pady=6).pack(
        side="left"
    )
    tk.Button(url_row, text="Calendar", command=state["do_calendar"], bg="#e5e7eb", fg=FG, relief="flat", padx=10).pack(
        side="left", padx=(6, 0)
    )
    tk.Label(parent, textvariable=state["status"], bg=WHITE, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w")
    tk.Label(parent, text="Company", bg=WHITE, fg=FG, font=("Segoe UI", 9)).pack(anchor="w", pady=(10, 0))
    tk.Entry(parent, textvariable=state["company"], relief="flat", bg="#f4f4f5", font=("Segoe UI", 10)).pack(
        fill="x", ipady=6
    )
    tk.Label(parent, text="Title / role", bg=WHITE, fg=FG, font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))
    tk.Entry(parent, textvariable=state["title"], relief="flat", bg="#f4f4f5", font=("Segoe UI", 10)).pack(
        fill="x", ipady=6
    )
    tk.Label(parent, text="Job description", bg=WHITE, fg=FG, font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))
    state["job_box"].pack(fill="both", expand=True, pady=(4, 0))
    tk.Label(parent, text="CV / Resume", bg=WHITE, fg=FG, font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))
    resume_dd = tk.OptionMenu(parent, state["resume"], *(state["resumes"] or [""]))
    resume_dd.configure(bg="#f4f4f5", relief="flat")
    resume_dd.pack(fill="x")
    tk.Label(parent, text="Documents", bg=WHITE, fg=FG, font=("Segoe UI", 9)).pack(anchor="w", pady=(10, 4))
    drop = tk.Canvas(parent, height=78, bg="#fafafa", highlightthickness=0, cursor="hand2")
    drop.pack(fill="x")

    def paint_drop(_event=None):
        drop.delete("all")
        wide = max(drop.winfo_width(), 200)
        drop.create_rectangle(3, 3, wide - 4, 74, dash=(5, 4), outline="#9ca3af")
        drop.create_text(wide // 2, 38, text=docs_label(state["docs"]), fill=MUTED, font=("Segoe UI", 9), width=wide - 24)

    def pick_docs(_event=None):
        paths = filedialog.askopenfilenames(
            parent=state["win"],
            initialdir=DOCUMENTS_DIR,
            filetypes=[("Docs", "*.pdf *.txt *.md"), ("All", "*.*")],
        )
        if paths:
            state["docs"].clear()
            state["docs"].extend(paths)
        paint_drop()

    drop.bind("<Configure>", paint_drop)
    drop.bind("<Button-1>", pick_docs)
    state["paint_drop"] = paint_drop


def build_prefs(parent, state):
    values, mapping = lang_choices()
    state["lang_map"] = mapping
    tk.Label(parent, text="Spoken language", bg=WHITE, fg=FG).pack(anchor="w")
    tk.OptionMenu(parent, state["lang_label"], *values).pack(fill="x")
    tk.Label(parent, text="Coding language", bg=WHITE, fg=FG).pack(anchor="w", pady=(8, 0))
    tk.OptionMenu(parent, state["coding"], *CODING_LANGUAGES).pack(fill="x")
    tk.Label(parent, text="Model", bg=WHITE, fg=FG).pack(anchor="w", pady=(8, 0))
    tk.OptionMenu(parent, state["model"], *SESSION_MODELS).pack(fill="x")
    tk.Label(parent, text="Answer length", bg=WHITE, fg=FG).pack(anchor="w", pady=(8, 0))
    tk.OptionMenu(parent, state["length"], "short", "medium", "long").pack(fill="x")
    tk.Checkbutton(parent, text="Auto Answer", variable=state["auto"], bg=WHITE).pack(anchor="w", pady=8)
    tk.Checkbutton(parent, text="Save transcript", variable=state["save_tr"], bg=WHITE).pack(anchor="w")
    tk.Checkbutton(
        parent,
        text="Also transcribe my mic (required for Take-mode practice)",
        variable=state["self_mic"],
        bg=WHITE,
        wraplength=420,
        justify="left",
    ).pack(anchor="w", pady=(4, 4))
    tk.Checkbutton(
        parent,
        text="Auto Screen on coding / on-screen questions (off by default)",
        variable=state["auto_screen"],
        bg=WHITE,
        wraplength=420,
        justify="left",
    ).pack(anchor="w")
    tk.Label(parent, text="Screen target", bg=WHITE, fg=FG).pack(anchor="w", pady=(8, 0))
    tk.OptionMenu(parent, state["screen_target"], "foreground", "monitor").pack(fill="x")
    tk.Label(parent, text="Instructions for answers", bg=WHITE, fg=FG).pack(anchor="w", pady=(8, 0))
    state["instr"].pack(fill="x", pady=(4, 8))
