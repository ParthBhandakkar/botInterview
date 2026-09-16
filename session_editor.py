"""session_editor.py — Mid-call Edit session (does not quit the overlay)."""

import tkinter as tk

from session_config import CODING_LANGUAGES, LANGUAGES, SessionConfig
from stealth_overlay import harden_window

BG = "#f4f4f5"
FG = "#111827"
WHITE = "#ffffff"


def show_edit_session(parent, config):
    """Toplevel on the overlay. Returns an updated SessionConfig or the original."""
    win = tk.Toplevel(parent)
    win.title("Edit session")
    win.configure(bg=WHITE)
    win.geometry("480x520+160+80")
    win.attributes("-topmost", True)
    try:
        win.update_idletasks()
        harden_window(win.winfo_id(), no_activate=False)
    except Exception:
        pass
    result = {"config": config}

    language = tk.StringVar(value=config.language or "en")
    length = tk.StringVar(value=config.answer_length or "medium")
    auto = tk.BooleanVar(value=bool(config.auto_answer))
    save_tr = tk.BooleanVar(value=bool(getattr(config, "save_transcript", True)))
    self_mic = tk.BooleanVar(value=bool(getattr(config, "transcribe_self", False)))
    auto_screen = tk.BooleanVar(value=bool(getattr(config, "auto_screen_context", False)))
    coding = tk.StringVar(value=getattr(config, "coding_language", "") or "Python")
    screen_target = tk.StringVar(value=getattr(config, "screen_target", "foreground") or "foreground")
    lang_values = ["{} — {}".format(code, name) for code, name in LANGUAGES]
    lang_map = {"{} — {}".format(code, name): code for code, name in LANGUAGES}
    lang_label = tk.StringVar(
        value=next((key for key, code in lang_map.items() if code == language.get()), lang_values[0])
    )

    tk.Label(win, text="Language", bg=WHITE, fg=FG).pack(anchor="w", padx=16, pady=(16, 0))
    tk.OptionMenu(win, lang_label, *lang_values).pack(fill="x", padx=16)
    tk.Label(win, text="Answer length", bg=WHITE, fg=FG).pack(anchor="w", padx=16, pady=(8, 0))
    tk.OptionMenu(win, length, "short", "medium", "long").pack(fill="x", padx=16)
    tk.Label(win, text="Coding language", bg=WHITE, fg=FG).pack(anchor="w", padx=16, pady=(8, 0))
    tk.OptionMenu(win, coding, *CODING_LANGUAGES).pack(fill="x", padx=16)
    tk.Checkbutton(win, text="Auto Answer", variable=auto, bg=WHITE).pack(anchor="w", padx=16, pady=8)
    tk.Checkbutton(win, text="Save transcript", variable=save_tr, bg=WHITE).pack(anchor="w", padx=16)
    tk.Checkbutton(win, text="Transcribe my mic", variable=self_mic, bg=WHITE).pack(anchor="w", padx=16)
    tk.Checkbutton(win, text="Auto Screen (coding / on-screen questions)", variable=auto_screen, bg=WHITE).pack(
        anchor="w", padx=16
    )
    tk.Label(win, text="Screen target", bg=WHITE, fg=FG).pack(anchor="w", padx=16, pady=(8, 0))
    tk.OptionMenu(win, screen_target, "foreground", "monitor").pack(fill="x", padx=16)
    tk.Label(win, text="Instructions", bg=WHITE, fg=FG).pack(anchor="w", padx=16, pady=(8, 0))
    box = tk.Text(win, height=8, wrap="word", bg=BG, relief="flat")
    box.insert("1.0", getattr(config, "instructions", "") or "")
    box.pack(fill="both", expand=True, padx=16, pady=6)

    def snapshot():
        return SessionConfig(
            mode=config.mode,
            company=config.company,
            title=config.title,
            job_description=config.job_description,
            resume_path=config.resume_path,
            document_paths=list(config.document_paths or []),
            language=lang_map.get(lang_label.get(), language.get()),
            model=config.model,
            answer_length=length.get(),
            auto_answer=bool(auto.get()),
            instructions=box.get("1.0", tk.END).strip(),
            save_transcript=bool(save_tr.get()),
            transcribe_self=bool(self_mic.get()),
            hotkeys=dict(config.hotkeys),
            profile_id=getattr(config, "profile_id", "") or "",
            job_url=getattr(config, "job_url", "") or "",
            coding_language=coding.get(),
            auto_screen_context=bool(auto_screen.get()),
            screen_target=screen_target.get() or "foreground",
            practice_defaults=dict(getattr(config, "practice_defaults", None) or {}),
        )

    def save():
        result["config"] = snapshot()
        win.destroy()

    def cancel():
        win.destroy()

    row = tk.Frame(win, bg=WHITE)
    row.pack(fill="x", padx=16, pady=10)
    tk.Button(row, text="Cancel", command=cancel, relief="flat").pack(side="right", padx=6)
    tk.Button(row, text="Save", command=save, bg="#111827", fg=WHITE, relief="flat", padx=12).pack(side="right")
    win.protocol("WM_DELETE_WINDOW", cancel)
    win.transient(parent)
    win.grab_set()
    win.wait_window()
    return result["config"]
