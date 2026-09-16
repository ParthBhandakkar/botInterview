"""practice_dialog.py — Scenario, difficulty, and required-mic mock setup."""

import tkinter as tk

from practice_engine import DIFFICULTIES, DEFAULT_COUNTS, scenario_catalog
from stealth_overlay import harden_window

WHITE = "#ffffff"
FG = "#111827"
MUTED = "#6b7280"
ACCENT = "#111827"


def practice_defaults(config=None):
    data = dict(getattr(config, "practice_defaults", None) or {})
    return {
        "scenario": data.get("scenario") or "general",
        "difficulty": data.get("difficulty") or "medium",
        "count": int(data.get("count") or DEFAULT_COUNTS["medium"]),
        "headphones": True,
    }


def validate_practice(choice, has_mic=False):
    if choice.get("mode") == "take" and not has_mic:
        return "Take mode needs your mic. Enable candidate transcription or wear headphones."
    if choice.get("scenario") not in {key for key, _label in scenario_catalog()}:
        return "Pick one of the eight scenarios."
    return ""


def show_practice_dialog(parent, config=None, on_submit=None):
    """Returns a practice choice dict or None."""
    result = {"choice": None}
    defaults = practice_defaults(config)
    win = tk.Toplevel(parent)
    win.title("Practice setup")
    win.configure(bg=WHITE)
    win.geometry("460x420+180+90")
    win.attributes("-topmost", True)
    try:
        win.update_idletasks()
        harden_window(win.winfo_id(), no_activate=False)
    except Exception:
        pass
    scenario = tk.StringVar(value=defaults["scenario"])
    difficulty = tk.StringVar(value=defaults["difficulty"])
    count = tk.StringVar(value=str(defaults["count"]))
    status = tk.StringVar(value="Headphones recommended so the avatar does not hear itself.")
    tk.Label(win, text="Mock interview", bg=WHITE, fg=FG, font=("Segoe UI", 12, "bold")).pack(
        anchor="w", padx=16, pady=(16, 6)
    )
    tk.Label(win, text="Take mode requires your mic. Submit answer sends the last candidate turn.", bg=WHITE, fg=MUTED, wraplength=420, justify="left").pack(
        anchor="w", padx=16
    )
    tk.Label(win, text="Scenario", bg=WHITE, fg=FG).pack(anchor="w", padx=16, pady=(10, 0))
    tk.OptionMenu(win, scenario, *[key for key, _label in scenario_catalog()]).pack(fill="x", padx=16)
    tk.Label(win, text="Difficulty", bg=WHITE, fg=FG).pack(anchor="w", padx=16, pady=(8, 0))
    tk.OptionMenu(win, difficulty, *DIFFICULTIES).pack(fill="x", padx=16)
    tk.Label(win, text="Question count", bg=WHITE, fg=FG).pack(anchor="w", padx=16, pady=(8, 0))
    tk.Entry(win, textvariable=count).pack(fill="x", padx=16)
    tk.Label(win, textvariable=status, bg=WHITE, fg=MUTED, wraplength=420, justify="left").pack(anchor="w", padx=16, pady=8)

    def choose():
        try:
            planned = int(count.get())
        except ValueError:
            planned = DEFAULT_COUNTS.get(difficulty.get(), 6)
        choice = {
            "scenario": scenario.get(),
            "difficulty": difficulty.get(),
            "count": planned,
            "mode": "take",
            "headphones": True,
        }
        error = validate_practice(choice, has_mic=True)
        if error:
            status.set(error)
            return
        result["choice"] = choice
        if on_submit:
            on_submit(choice)
        win.destroy()

    row = tk.Frame(win, bg=WHITE)
    row.pack(fill="x", padx=16, pady=12)
    tk.Button(row, text="Cancel", command=win.destroy, relief="flat").pack(side="right", padx=6)
    tk.Button(row, text="Start practice", command=choose, bg=ACCENT, fg=WHITE, relief="flat", padx=12).pack(side="right")
    win.transient(parent)
    win.wait_window()
    return result["choice"]
