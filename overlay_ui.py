"""overlay_ui.py — Compact Parakeet-style call bar and answer card."""

import tkinter as tk

from overlay_card import configure_card_tags, paint_card
from overlay_layout import (
    BAR,
    BAR_H,
    BG,
    CARD_MIN_H,
    CONVO_H,
    FG,
    MIN_W,
    MUTED,
    NUDGE_PX,
    PILL,
    TIMER_BG,
    TIMER_FG,
    TRANSCRIPT_H,
    HoverTip,
    IconToggle,
    PillButton,
    chrome_height,
    draw_round_rect,
    load_prefs,
    save_prefs,
)
from stealth_overlay import apply_round_corners


class OverlayChrome:
    """Stealth call chrome: toolbar, transcript strip, then a floating answer card."""

    def __init__(self, parent, callbacks):
        self.parent = parent
        self.cb = callbacks
        parent.update_idletasks()
        self.prefs = load_prefs(parent.winfo_screenwidth(), parent.winfo_screenheight())
        self._debug_buf = []
        self._chat_shown = False
        self._convo_shown = False
        self._panel_shown = False
        self._generating = False
        self._card = None
        self._convo = []
        self._wave = [2] * 8
        self._build()
        self.apply_prefs()

    def _build(self):
        parent = self.parent
        parent.configure(bg=BG)
        self.toolbar = tk.Frame(parent, bg=BAR, height=BAR_H)
        self.toolbar.pack(fill="x", side="top")
        self.toolbar.pack_propagate(False)

        left = tk.Frame(self.toolbar, bg=BAR)
        left.pack(side="left", padx=8)
        mark = tk.Canvas(left, width=18, height=18, bg=BAR, highlightthickness=0)
        mark.create_oval(2, 2, 16, 16, fill="#22c55e", outline="")
        mark.pack(side="left", padx=(0, 6))
        self.sys_btn = IconToggle(left, "sys", self.cb.get("on_listen"))
        self.sys_btn.pack(side="left", padx=2)
        HoverTip(self.sys_btn, "System audio  F7")
        self.mic_btn = IconToggle(left, "mic", self.cb.get("on_self_listen"))
        self.mic_btn.pack(side="left", padx=2)
        HoverTip(self.mic_btn, "Your mic  (optional)")

        actions = tk.Frame(self.toolbar, bg=BAR)
        actions.pack(side="left", padx=8)
        self.answer_btn = PillButton(actions, "Answer", "F2", self.cb.get("on_answer"), 100)
        self.shot_btn = PillButton(actions, "Screenshot", "F8", self.cb.get("on_screenshot"), 118)
        self.chat_btn = PillButton(actions, "Chat", "F3", self.cb.get("on_chat"), 86)
        self.auto_btn = PillButton(actions, "Auto", "F6", self.cb.get("on_auto"), 86)
        for btn in (self.answer_btn, self.shot_btn, self.chat_btn, self.auto_btn):
            btn.pack(side="left", padx=4, pady=10)
        HoverTip(self.answer_btn, "Answer from recent transcript")
        HoverTip(self.shot_btn, "Solve what is on screen")
        HoverTip(self.chat_btn, "Type a follow-up")
        HoverTip(self.auto_btn, "Auto-detect questions")

        right = tk.Frame(self.toolbar, bg=BAR)
        right.pack(side="right", padx=8)
        handle = tk.Label(right, text="⠿", bg=BAR, fg=MUTED, cursor="fleur", font=("Segoe UI", 11))
        handle.pack(side="right", padx=4)
        handle.bind("<ButtonPress-1>", self.cb.get("on_drag_start"))
        handle.bind("<B1-Motion>", self.cb.get("on_drag"))
        HoverTip(handle, "Drag  |  Ctrl+Shift+arrows")
        self.timer_canvas = tk.Canvas(right, width=72, height=28, bg=BAR, highlightthickness=0)
        self.timer_canvas.pack(side="right", padx=6)
        menu_btn = tk.Button(
            right, text="⋮", command=self._menu, bg=BAR, fg=FG, relief="flat", width=2, font=("Segoe UI", 11)
        )
        menu_btn.pack(side="right")
        HoverTip(menu_btn, "Move, size, opacity, edit session")
        hide_btn = tk.Button(
            right,
            text="—",
            command=self.cb.get("on_collapse", lambda: None),
            bg=BAR,
            fg=FG,
            relief="flat",
            width=2,
        )
        hide_btn.pack(side="right")
        HoverTip(hide_btn, "Collapse  F4")
        self.toolbar.bind("<ButtonPress-1>", self.cb.get("on_drag_start"))
        self.toolbar.bind("<B1-Motion>", self.cb.get("on_drag"))
        self._draw_timer("00:00")

        self.transcript_frame = tk.Frame(parent, bg="#0a0a0a", height=TRANSCRIPT_H)
        self.transcript_frame.pack_propagate(False)
        self.meter = tk.Canvas(self.transcript_frame, width=42, height=22, bg="#0a0a0a", highlightthickness=0)
        self.meter.pack(side="left", padx=8)
        self.transcript_var = tk.StringVar(value="Listening...")
        tk.Label(
            self.transcript_frame,
            textvariable=self.transcript_var,
            bg="#0a0a0a",
            fg="#d4d4d8",
            anchor="w",
            font=("Segoe UI", 10),
        ).pack(side="left", fill="x", expand=True)
        tk.Button(
            self.transcript_frame,
            text="Clear",
            command=self.clear_transcript,
            bg="#0a0a0a",
            fg=MUTED,
            relief="flat",
        ).pack(side="right", padx=4)
        tk.Button(
            self.transcript_frame,
            text="Conv",
            command=self.toggle_conversation,
            bg="#0a0a0a",
            fg=MUTED,
            relief="flat",
        ).pack(side="right")

        self.convo_frame = tk.Frame(parent, bg="#080808", height=CONVO_H)
        self.convo_text = tk.Text(
            self.convo_frame,
            bg="#080808",
            fg="#d4d4d8",
            height=6,
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 9),
            wrap="word",
        )
        self.convo_text.pack(fill="both", expand=True, padx=10, pady=6)

        self.chat_frame = tk.Frame(parent, bg=BG)
        self.chat_entry = tk.Entry(
            self.chat_frame, bg="#1a1a1a", fg=FG, insertbackground=FG, relief="flat", font=("Segoe UI", 10)
        )
        self.chat_entry.pack(side="left", fill="x", expand=True, padx=10, pady=6, ipady=6)
        self.chat_entry.bind("<Return>", lambda _e: self.cb.get("on_chat_send", lambda: None)())
        tk.Button(
            self.chat_frame,
            text="Send",
            command=self.cb.get("on_chat_send", lambda: None),
            bg=PILL,
            fg=FG,
            relief="flat",
        ).pack(side="right", padx=10)

        self.panel = tk.Frame(parent, bg=BG)
        nav = tk.Frame(self.panel, bg=BG)
        nav.pack(fill="x", padx=8, pady=(6, 0))
        tk.Button(nav, text="←", command=self.cb.get("on_prev"), bg=BG, fg=FG, relief="flat").pack(side="left")
        tk.Button(nav, text="→", command=self.cb.get("on_next"), bg=BG, fg=FG, relief="flat").pack(side="left")
        self.status_var = tk.StringVar(value="")
        tk.Label(nav, textvariable=self.status_var, bg=BG, fg="#fbbf24", font=("Segoe UI", 9)).pack(
            side="left", padx=8
        )
        tk.Button(nav, text="Clear", command=self.cb.get("on_clear"), bg=BG, fg=MUTED, relief="flat").pack(
            side="right"
        )
        tk.Button(nav, text="Copy code", command=self.cb.get("on_copy_code"), bg=BG, fg=MUTED, relief="flat").pack(
            side="right"
        )
        tk.Button(nav, text="Copy", command=self.cb.get("on_copy"), bg=BG, fg=MUTED, relief="flat").pack(
            side="right"
        )
        tk.Button(nav, text="Longer", command=self.cb.get("on_longer"), bg=BG, fg=MUTED, relief="flat").pack(
            side="right"
        )
        tk.Button(nav, text="Shorter", command=self.cb.get("on_shorter"), bg=BG, fg=MUTED, relief="flat").pack(
            side="right"
        )
        tk.Button(nav, text="Regenerate", command=self.cb.get("on_regen"), bg=BG, fg=MUTED, relief="flat").pack(
            side="right"
        )
        self.meta_var = tk.StringVar(value="")
        tk.Label(nav, textvariable=self.meta_var, bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(
            side="left", padx=8
        )

        self.answer_text = tk.Text(
            self.panel,
            bg=BG,
            fg=FG,
            wrap="word",
            borderwidth=0,
            highlightthickness=0,
            padx=16,
            pady=8,
            insertbackground=BG,
        )
        self.answer_text.pack(expand=True, fill="both")
        configure_card_tags(self.answer_text)
        paint_card(self.answer_text, None)

        self.debug_text = tk.Text(parent, bg="#050505", fg="#6b7280", height=5, borderwidth=0, font=("Consolas", 8))
        self.grip = tk.Frame(parent, bg="#3f3f46", width=14, height=14, cursor="sizing")
        self.grip.bind("<ButtonPress-1>", self.cb.get("on_resize_start"))
        self.grip.bind("<B1-Motion>", self.cb.get("on_resize"))

    def min_size(self):
        return (MIN_W, self._desired_height() if not self._panel_shown else 280)

    def _desired_height(self):
        return chrome_height(
            collapsed=bool(self.prefs.get("collapsed")),
            show_transcript=bool(self.prefs.get("show_transcript", True)),
            chat=self._chat_shown,
            conversation=self._convo_shown,
            panel=self._panel_shown,
            panel_h=int(self.prefs.get("h") or CARD_MIN_H),
        )

    def apply_prefs(self):
        prefs = self.prefs
        self.parent.geometry(
            "{}x{}+{}+{}".format(prefs["w"], self._desired_height(), prefs["x"], prefs["y"])
        )
        self.parent.wm_attributes("-alpha", float(prefs["opacity"]))
        size = int(prefs["font_size"])
        configure_card_tags(self.answer_text, size)
        self._layout()

    def _layout(self):
        collapsed = bool(self.prefs.get("collapsed"))
        if collapsed:
            self.transcript_frame.pack_forget()
            self.convo_frame.pack_forget()
            self.chat_frame.pack_forget()
            self.panel.pack_forget()
            self.debug_text.pack_forget()
            self.grip.place_forget()
        else:
            if self.prefs.get("show_transcript", True):
                self.transcript_frame.pack(fill="x", after=self.toolbar)
            else:
                self.transcript_frame.pack_forget()
            if self._convo_shown:
                self.convo_frame.pack(fill="x")
            else:
                self.convo_frame.pack_forget()
            if self._chat_shown:
                self.chat_frame.pack(fill="x")
            else:
                self.chat_frame.pack_forget()
            if self._panel_shown:
                self.panel.pack(expand=True, fill="both")
                self.grip.place(relx=1.0, rely=1.0, anchor="se")
            else:
                self.panel.pack_forget()
                self.grip.place_forget()
            if self.prefs.get("show_debug"):
                self.debug_text.pack(fill="x")
            else:
                self.debug_text.pack_forget()
        wide = max(self.parent.winfo_width(), int(self.prefs.get("w") or MIN_W))
        self.parent.geometry("{}x{}".format(wide, self._desired_height()))
        self._apply_round()

    def _apply_round(self):
        try:
            self.parent.update_idletasks()
            apply_round_corners(
                self.parent.winfo_id(),
                self.parent.winfo_width(),
                self.parent.winfo_height(),
                18,
            )
        except Exception:
            pass

    def remember_size(self, width, height):
        self.prefs["w"] = int(width)
        if self._panel_shown and not self.prefs.get("collapsed"):
            self.prefs["h"] = int(height)
        self._apply_round()

    def persist_geometry(self):
        self.prefs["x"] = self.parent.winfo_x()
        self.prefs["y"] = self.parent.winfo_y()
        self.prefs["w"] = self.parent.winfo_width()
        if self._panel_shown and not self.prefs.get("collapsed"):
            self.prefs["h"] = self.parent.winfo_height()
        save_prefs(self.prefs)

    def nudge(self, dx=0, dy=0):
        x = self.parent.winfo_x() + int(dx)
        y = self.parent.winfo_y() + int(dy)
        self.parent.geometry("+{}+{}".format(max(0, x), max(0, y)))
        self.persist_geometry()

    def nudge_size(self, dw=0, dh=0):
        self._panel_shown = True
        wide = max(MIN_W, self.parent.winfo_width() + int(dw))
        high = max(280, self.parent.winfo_height() + int(dh))
        self.parent.geometry("{}x{}".format(wide, high))
        self.remember_size(wide, high)
        self._layout()

    def set_collapsed(self, collapsed):
        self.prefs["collapsed"] = bool(collapsed)
        self._layout()
        save_prefs(self.prefs)

    def toggle_collapsed(self):
        self.set_collapsed(not self.prefs.get("collapsed"))

    def set_capture(self, kind, listening):
        live = bool(listening)
        self.sys_btn.set_active(live and kind in ("PROCESS", "LOOPBACK", "MIC"))
        if not live:
            self.sys_btn.set_active(False)

    def set_self_listen(self, on):
        self.mic_btn.set_active(bool(on))

    def set_auto(self, on):
        self.auto_btn.set_active(bool(on))

    def _draw_timer(self, text):
        self.timer_canvas.delete("all")
        draw_round_rect(self.timer_canvas, 1, 1, 71, 27, 12, TIMER_BG)
        self.timer_canvas.create_text(36, 14, text=text, fill=TIMER_FG, font=("Segoe UI", 10, "bold"))

    def set_timer(self, seconds):
        minutes, secs = divmod(max(0, int(seconds)), 60)
        self._draw_timer("{:02d}:{:02d}".format(minutes, secs))

    def set_partial(self, text):
        self.transcript_var.set((text or "Listening...")[:180])

    def set_level(self, rms):
        peak = max(0.08, min(1.0, float(rms or 0)))
        self._wave = [max(2, int(peak * (8 + (index % 5) * 2))) for index in range(8)]
        self.meter.delete("all")
        for index, height in enumerate(self._wave):
            x = 3 + index * 5
            self.meter.create_rectangle(x, 22 - height, x + 3, 22, fill="#22c55e", outline="")

    def set_generating(self, on, draft=""):
        self._generating = bool(on)
        self.status_var.set("Generating..." if on else "")
        if on:
            self.transcript_var.set("Answering...")
            self._panel_shown = True
            paint_card(self.answer_text, self._card, generating=True, draft=draft)
            self._layout()

    def set_hold_state(self, text):
        if self._generating:
            return
        if text:
            self.transcript_var.set((text or "")[:180])

    def _idle_strip(self):
        if self._convo:
            self.transcript_var.set(self._convo[-1][:180])
        else:
            self.transcript_var.set("Listening...")

    def show_draft(self, text):
        self._panel_shown = True
        self.transcript_var.set("Answering...")
        paint_card(self.answer_text, None, generating=True, draft=(text or "")[-1200:])
        self._layout()

    def show_card(self, card, index=0, total=0, meta=""):
        self._card = card
        self._generating = False
        self._panel_shown = True
        if total:
            self.status_var.set("{}/{}".format(index + 1, total))
        elif card is None:
            self.status_var.set("")
        self.meta_var.set(meta or "")
        paint_card(self.answer_text, card, generating=False)
        self._idle_strip()
        self._layout()

    def current_card(self):
        return self._card

    def add_conversation(self, speaker, text):
        line = "{}: {}".format(speaker, (text or "").strip())
        if not (text or "").strip():
            return
        self._convo.append(line)
        self.convo_text.insert(tk.END, line + "\n")
        self.convo_text.see(tk.END)
        self.set_partial(text)

    def toggle_conversation(self):
        self._convo_shown = not self._convo_shown
        self._layout()

    def clear_transcript(self):
        self.transcript_var.set("Listening...")
        self._convo = []
        self.convo_text.delete("1.0", tk.END)

    def chat_open(self):
        return bool(self._chat_shown)

    def show_chat(self, show=True):
        self._chat_shown = bool(show)
        self.chat_btn.set_active(self._chat_shown)
        self._layout()
        if show:
            self.chat_entry.focus_set()

    def toggle_chat(self):
        self.show_chat(not self._chat_shown)

    def pop_chat(self):
        text = self.chat_entry.get().strip()
        self.chat_entry.delete(0, tk.END)
        return text

    def add_text(self, text, tag=None, end="\n"):
        line = "{}{}".format(text, end)
        try:
            print(text)
        except Exception:
            pass
        self._debug_buf.append(line)
        if self.prefs.get("show_debug"):
            self.debug_text.insert(tk.END, line)
            self.debug_text.see(tk.END)
        if tag == "user":
            if text.startswith("[Hearing]: "):
                self.set_partial(text[len("[Hearing]: "):].strip())
            elif text.startswith("[Transcript]: "):
                self.add_conversation("Interviewer", text[len("[Transcript]: "):].strip())
            elif text.startswith("[YOU]: "):
                self.add_conversation("You", text[len("[YOU]: "):].strip())
            elif text.startswith("[CANDIDATE]: "):
                self.add_conversation("Candidate", text[len("[CANDIDATE]: "):].strip())
            elif text.startswith("[Candidate]: "):
                self.add_conversation("Candidate", text[len("[Candidate]: "):].strip())

    def _menu(self):
        menu = tk.Menu(self.parent, tearoff=0, bg=BAR, fg=FG)
        menu.add_command(label="Move left", command=lambda: self.nudge(-NUDGE_PX, 0))
        menu.add_command(label="Move right", command=lambda: self.nudge(NUDGE_PX, 0))
        menu.add_command(label="Move up", command=lambda: self.nudge(0, -NUDGE_PX))
        menu.add_command(label="Move down", command=lambda: self.nudge(0, NUDGE_PX))
        menu.add_command(label="Wider", command=lambda: self.nudge_size(80, 0))
        menu.add_command(label="Taller", command=lambda: self.nudge_size(0, 80))
        menu.add_separator()
        menu.add_command(label="Opacity +", command=lambda: self._nudge_opacity(0.05))
        menu.add_command(label="Opacity -", command=lambda: self._nudge_opacity(-0.05))
        menu.add_command(label="Font +", command=lambda: self._nudge_font(1))
        menu.add_command(label="Font -", command=lambda: self._nudge_font(-1))
        menu.add_command(label="Transcript bar", command=lambda: self._toggle_pref("show_transcript"))
        menu.add_command(label="Conversation", command=self.toggle_conversation)
        menu.add_command(label="Debug log", command=lambda: self._toggle_pref("show_debug"))
        menu.add_separator()
        menu.add_command(label="Edit session", command=self.cb.get("on_edit", lambda: None))
        menu.add_command(label="Job workspace", command=self.cb.get("on_workspace", lambda: None))
        menu.add_command(label="Debrief / history", command=self.cb.get("on_debrief", lambda: None))
        menu.add_command(label="Open notes folder", command=self.cb.get("on_open_notes", lambda: None))
        menu.add_command(label="Toggle Auto Screen", command=self.cb.get("on_auto_screen", lambda: None))
        menu.add_command(label="End session", command=self.cb.get("on_end", lambda: None))
        menu.add_command(label="Quit", command=self.cb.get("on_quit", lambda: None))
        try:
            menu.tk_popup(self.parent.winfo_pointerx(), self.parent.winfo_pointery())
        finally:
            menu.grab_release()

    def _nudge_opacity(self, delta):
        value = min(0.95, max(0.60, float(self.prefs["opacity"]) + delta))
        self.prefs["opacity"] = round(value, 2)
        self.parent.wm_attributes("-alpha", self.prefs["opacity"])
        save_prefs(self.prefs)

    def _nudge_font(self, delta):
        self.prefs["font_size"] = int(min(20, max(10, int(self.prefs["font_size"]) + delta)))
        self.apply_prefs()
        save_prefs(self.prefs)

    def set_auto_screen(self, on):
        self.status_var.set("Auto Screen {}".format("ON" if on else "OFF"))

    def _toggle_pref(self, key):
        self.prefs[key] = not bool(self.prefs.get(key))
        self._layout()
        save_prefs(self.prefs)
