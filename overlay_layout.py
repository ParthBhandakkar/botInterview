"""overlay_layout.py — Overlay prefs, pill buttons, and height math."""

import json
import os
import tkinter as tk

from session_config import ROOT
from stealth_overlay import harden_window

PREFS_PATH = os.path.join(ROOT, "overlay_prefs.json")
PREFS_VERSION = 2
BG = "#0c0c0c"
BAR = "#141414"
FG = "#f5f5f5"
MUTED = "#9ca3af"
PILL = "#1f1f1f"
PILL_HOVER = "#2b2b2b"
PILL_ON = "#166534"
CODE_BG = "#070707"
TIMER_BG = "#3f1212"
TIMER_FG = "#f87171"

BAR_H = 54
TRANSCRIPT_H = 42
CHAT_H = 44
CONVO_H = 150
CARD_MIN_H = 520
BAR_W = 1000
MIN_W = 760
NUDGE_PX = 40

DEFAULT_PREFS = {
    "prefs_version": PREFS_VERSION,
    "x": 80,
    "y": 12,
    "w": BAR_W,
    "h": CARD_MIN_H,
    "opacity": 0.88,
    "font_size": 12,
    "show_transcript": True,
    "show_debug": False,
    "collapsed": False,
}


def default_placement(screen_w, screen_h=1080):
    """Park the bar at the top center, like Parakeet during a call."""
    wide = min(BAR_W, max(MIN_W, int(screen_w) - 72))
    return {
        "x": max(24, (int(screen_w) - wide) // 2),
        "y": 12,
        "w": wide,
        "h": BAR_H + TRANSCRIPT_H,
    }


def chrome_height(
    collapsed,
    show_transcript=True,
    chat=False,
    conversation=False,
    panel=False,
    panel_h=CARD_MIN_H,
):
    if collapsed:
        return BAR_H
    height = BAR_H
    if show_transcript:
        height += TRANSCRIPT_H
    if conversation:
        height += CONVO_H
    if chat:
        height += CHAT_H
    if panel:
        return max(height + 220, int(panel_h))
    return height


def merge_overlay_prefs(saved, screen_w=1920, screen_h=1080):
    """v1 geometry was a huge corner box. v2 resets position to the top bar."""
    data = dict(DEFAULT_PREFS)
    data.update(default_placement(screen_w, screen_h))
    saved = dict(saved or {})
    for key in ("opacity", "font_size", "show_transcript", "show_debug"):
        if key in saved:
            data[key] = saved[key]
    if int(saved.get("prefs_version") or 0) == PREFS_VERSION:
        for key in ("x", "y", "w", "h", "collapsed"):
            if key in saved:
                data[key] = saved[key]
    else:
        data["collapsed"] = False
    data["prefs_version"] = PREFS_VERSION
    return data


def load_prefs(screen_w=1920, screen_h=1080):
    saved = {}
    if os.path.isfile(PREFS_PATH):
        try:
            with open(PREFS_PATH, "r", encoding="utf-8") as handle:
                saved = json.load(handle) or {}
        except Exception:
            saved = {}
    return merge_overlay_prefs(saved, screen_w, screen_h)


def save_prefs(prefs):
    try:
        with open(PREFS_PATH, "w", encoding="utf-8") as handle:
            json.dump(prefs, handle, indent=2)
    except Exception:
        pass


def draw_round_rect(canvas, x1, y1, x2, y2, radius, fill):
    radius = max(1, min(int(radius), int((x2 - x1) / 2), int((y2 - y1) / 2)))
    canvas.create_arc(x1, y1, x1 + 2 * radius, y1 + 2 * radius, start=90, extent=90, fill=fill, outline=fill)
    canvas.create_arc(x2 - 2 * radius, y1, x2, y1 + 2 * radius, start=0, extent=90, fill=fill, outline=fill)
    canvas.create_arc(x1, y2 - 2 * radius, x1 + 2 * radius, y2, start=180, extent=90, fill=fill, outline=fill)
    canvas.create_arc(x2 - 2 * radius, y2 - 2 * radius, x2, y2, start=270, extent=90, fill=fill, outline=fill)
    canvas.create_rectangle(x1 + radius, y1, x2 - radius, y2, fill=fill, outline="")
    canvas.create_rectangle(x1, y1 + radius, x2, y2 - radius, fill=fill, outline="")


class HoverTip:
    """Short shortcut hint on hover, the way Parakeet labels its buttons."""

    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self._tip = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")

    def _show(self, _event=None):
        if self._tip is not None or not self.text:
            return
        x = self.widget.winfo_rootx() + 8
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self._tip = tk.Toplevel(self.widget)
        self._tip.wm_overrideredirect(True)
        self._tip.wm_geometry("+{}+{}".format(x, y))
        try:
            self._tip.update_idletasks()
            harden_window(self._tip.winfo_id(), no_activate=True)
        except Exception:
            pass
        tk.Label(
            self._tip,
            text=self.text,
            bg="#1f1f1f",
            fg=FG,
            font=("Segoe UI", 8),
            padx=8,
            pady=3,
        ).pack()

    def _hide(self, _event=None):
        tip = self._tip
        self._tip = None
        if tip is not None:
            try:
                tip.destroy()
            except Exception:
                pass


class IconToggle(tk.Canvas):
    """Laptop (system audio) or mic glyph, green when live."""

    def __init__(self, master, kind, command=None, size=28):
        super().__init__(master, width=size, height=size, bg=BAR, highlightthickness=0, cursor="hand2")
        self._kind = kind
        self._command = command
        self._on = False
        self.bind("<Button-1>", lambda _e: self._command and self._command())
        self._draw()

    def set_active(self, on):
        self._on = bool(on)
        self._draw()

    def _draw(self):
        self.delete("all")
        color = "#22c55e" if self._on else MUTED
        if self._kind == "sys":
            self.create_rectangle(6, 8, 22, 18, outline=color, width=2)
            self.create_line(10, 22, 18, 22, fill=color, width=2)
        else:
            self.create_oval(10, 5, 18, 16, outline=color, width=2)
            self.create_line(14, 16, 14, 21, fill=color, width=2)
            self.create_line(10, 21, 18, 21, fill=color, width=2)


class PillButton(tk.Canvas):
    """Dark rounded action, with an optional hotkey hint under the label."""

    def __init__(self, master, text, hint="", command=None, width=118, height=34):
        super().__init__(master, width=width, height=height, bg=BAR, highlightthickness=0, cursor="hand2")
        self._text = text
        self._hint = hint
        self._command = command
        self._active = False
        self._hover = False
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self._draw()

    def set_active(self, on):
        self._active = bool(on)
        self._draw()

    def _set_hover(self, on):
        self._hover = bool(on)
        self._draw()

    def _click(self, _event):
        if self._command:
            self._command()

    def _draw(self):
        self.delete("all")
        wide = int(self["width"])
        high = int(self["height"])
        if self._active:
            fill = PILL_ON
        elif self._hover:
            fill = PILL_HOVER
        else:
            fill = PILL
        draw_round_rect(self, 1, 1, wide - 1, high - 1, 15, fill)
        if self._hint:
            self.create_text(wide // 2, high // 2 - 6, text=self._text, fill=FG, font=("Segoe UI", 9, "bold"))
            self.create_text(wide // 2, high // 2 + 8, text=self._hint, fill=MUTED, font=("Segoe UI", 7))
        else:
            self.create_text(wide // 2, high // 2, text=self._text, fill=FG, font=("Segoe UI", 9, "bold"))
