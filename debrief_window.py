"""debrief_window.py — Hardened debrief Toplevel and trend view-models."""

import os
import tkinter as tk

from job_store import load_json
from practice_engine import next_practice_from_debrief
from stealth_overlay import harden_window

WHITE = "#ffffff"
FG = "#111827"
MUTED = "#6b7280"
ACCENT = "#111827"
DIMENSIONS = ("clarity", "structure", "specificity", "relevance", "role_depth")


def trend_eligibility(summaries):
    comparable = [item for item in summaries or () if item.get("session_type") == "live"]
    if len(comparable) < 2:
        return {
            "eligible": False,
            "note": "Trends appear after two comparable live sessions. Missing evidence is explained, not shown as zero.",
            "values": [],
        }
    return {
        "eligible": True,
        "note": "Estimated direction only, not a calibrated grade.",
        "values": [item.get("estimated_trend") for item in comparable if item.get("estimated_trend") is not None],
    }


def next_practice_label(debrief):
    scenario = next_practice_from_debrief(debrief or {})
    return "Next practice: {}".format(scenario.replace("_", " "))


def debrief_sections(payload):
    data = payload or {}
    return {
        "overview": data.get("status") or "none",
        "bands": data.get("bands") or {},
        "questions": data.get("questions") or [],
        "metrics": data.get("metrics") or {},
        "trend": data.get("estimated_trend"),
        "note": data.get("estimated_trend_note") or "",
        "next": next_practice_label(data),
    }


def show_debrief_window(parent, session_dir, payload=None, on_retry=None, on_practice=None, on_generate=None):
    data = payload if payload is not None else (load_json(os.path.join(session_dir, "debrief.json")) or {})
    sections = debrief_sections(data)
    win = tk.Toplevel(parent)
    win.title("Session debrief")
    win.configure(bg=WHITE)
    win.geometry("640x560+150+70")
    win.attributes("-topmost", True)
    try:
        win.update_idletasks()
        harden_window(win.winfo_id(), no_activate=False)
    except Exception:
        pass
    tk.Label(win, text="Debrief", bg=WHITE, fg=FG, font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=16, pady=(16, 4))
    tk.Label(win, text="Status: {}".format(sections["overview"]), bg=WHITE, fg=MUTED).pack(anchor="w", padx=16)
    if sections["trend"] is None and sections["overview"] == "not_enough_evidence":
        tk.Label(win, text="No candidate speech. Delivery scores are withheld.", bg=WHITE, fg=MUTED, wraplength=600).pack(
            anchor="w", padx=16, pady=4
        )
    elif sections["trend"] is not None:
        tk.Label(win, text="Estimated trend (not a grade): {}".format(sections["trend"]), bg=WHITE, fg=FG).pack(
            anchor="w", padx=16, pady=4
        )
    box = tk.Text(win, wrap="word", height=18, relief="flat", bg="#fafafa")
    lines = ["## Overview", sections["overview"], "", "## Dimensions"]
    for name in DIMENSIONS:
        lines.append("- {}: {}".format(name.replace("_", " ").title(), (sections["bands"] or {}).get(name)))
    lines.append("")
    lines.append("## Question review")
    for item in sections["questions"][:12]:
        lines.append("- {}".format(item.get("question") or ""))
        if item.get("improve"):
            lines.append("  improve: {}".format(item.get("improve")))
    metrics = sections["metrics"] or {}
    lines.extend(["", "## Delivery"])
    if metrics.get("candidate_speech"):
        lines.append("- talk share: {}".format(metrics.get("talk_share")))
        lines.append("- mean answer words: {}".format(metrics.get("mean_answer_words")))
        lines.append("- fillers: {}".format(metrics.get("filler_count")))
    else:
        lines.append("Delivery scores withheld: no candidate speech.")
    lines.extend(["", "## Transcript", (data.get("notes_markdown") or "See transcript.txt in the session folder.")[:800]])
    lines.extend(["", sections["next"]])
    box.insert("1.0", "\n".join(lines))
    box.configure(state="disabled")
    box.pack(fill="both", expand=True, padx=16, pady=8)
    row = tk.Frame(win, bg=WHITE)
    row.pack(fill="x", padx=16, pady=8)
    if on_generate:
        tk.Button(row, text="Generate debrief", command=lambda: on_generate(session_dir), relief="flat").pack(side="left")
    if on_retry:
        tk.Button(row, text="Retry", command=lambda: on_retry(session_dir), relief="flat").pack(side="left", padx=6)
    if on_practice:
        tk.Button(row, text="Open Practice", command=lambda: on_practice(next_practice_from_debrief(data)), bg=ACCENT, fg=WHITE, relief="flat").pack(
            side="right"
        )
    tk.Button(row, text="Close", command=win.destroy, relief="flat").pack(side="right", padx=6)
    return win
