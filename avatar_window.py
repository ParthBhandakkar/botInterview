"""
avatar_window.py — Visible talking-head window for the avatar layer.

This window is intentionally capturable (no stealth flags) so it can sit
on a second monitor or in OBS. Enroll with python identity_capture.py so the
window shows you sitting — not a cartoon stand-in.
"""

import random
import time
import tkinter as tk
from typing import Optional

from PIL import Image, ImageDraw, ImageTk

from avatar_portrait import SittingIdentity
from avatar_session import AvatarRole, InterviewPhase, phase_label, role_label

WINDOW_W = 520
WINDOW_H = 720
FACE_W = 480
FACE_H = 560


def loading_canvas_active(video_live: bool) -> bool:
    """True while dots/MuseTalk are still loading; sitting.avi must not loop yet."""
    return not bool(video_live)


class AvatarWindow(tk.Toplevel):
    """Talking portrait driven by TTS start/stop, not by replacing STT/LLM."""

    def __init__(
        self,
        parent,
        on_close=None,
        on_take=None,
        on_give=None,
        on_stop_session=None,
        on_submit=None,
    ):
        super().__init__(parent)
        self.title("Digital Avatar")
        self.geometry(f"{WINDOW_W}x{WINDOW_H}+720+80")
        self.configure(bg="#111111")
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self._on_close = on_close
        self._on_take = on_take
        self._on_give = on_give
        self._on_stop_session = on_stop_session
        self._on_submit = on_submit
        self.protocol("WM_DELETE_WINDOW", self._request_close)

        self._talking = False
        self._blink = 1.0
        self._next_blink = time.time() + 3.0
        self._photo = None
        self._identity = SittingIdentity(FACE_W, FACE_H)
        self._base_image = self._draw_default_face()
        self._visible = False
        self._video_live = False
        self._phase_text = "Choose Take interview or Give interview"
        self._running = False
        self._active_role = None

        self._status = tk.Label(
            self,
            text=self._phase_text,
            font=("Segoe UI", 10),
            bg="#111111",
            fg="#9aa0a6",
            wraplength=WINDOW_W - 24,
        )
        self._status.pack(pady=(12, 4), padx=12)

        btn_row = tk.Frame(self, bg="#111111")
        btn_row.pack(pady=(0, 6))

        self._btn_take = tk.Button(
            btn_row,
            text="Take interview",
            command=self._click_take,
            bg="#1f2937",
            fg="#e5e7eb",
            activebackground="#374151",
            activeforeground="#ffffff",
            relief="flat",
            padx=10,
            pady=4,
        )
        self._btn_take.pack(side="left", padx=4)

        self._btn_give = tk.Button(
            btn_row,
            text="Give interview",
            command=self._click_give,
            bg="#1f2937",
            fg="#e5e7eb",
            activebackground="#374151",
            activeforeground="#ffffff",
            relief="flat",
            padx=10,
            pady=4,
        )
        self._btn_give.pack(side="left", padx=4)

        self._btn_stop = tk.Button(
            btn_row,
            text="Stop",
            command=self._click_stop,
            bg="#1f2937",
            fg="#e5e7eb",
            activebackground="#374151",
            activeforeground="#ffffff",
            relief="flat",
            padx=10,
            pady=4,
            state="disabled",
        )
        self._btn_stop.pack(side="left", padx=4)
        self._btn_submit = tk.Button(
            btn_row,
            text="Submit answer",
            command=self._click_submit,
            bg="#1f2937",
            fg="#e5e7eb",
            activebackground="#374151",
            activeforeground="#ffffff",
            relief="flat",
            padx=10,
            pady=4,
            state="disabled",
        )
        self._btn_submit.pack(side="left", padx=4)

        self._canvas = tk.Label(self, bg="#111111", bd=0)
        self._canvas.pack(expand=True)

        self._hint = tk.Label(
            self,
            text="Give: answers as you, cloned voice, MuseTalk lips on your sitting clip.\n"
            "Take: you practice while the same likeness asks questions.\n"
            "Run python identity_capture.py once, then setup_musetalk.bat.",
            font=("Segoe UI", 8),
            bg="#111111",
            fg="#5f6368",
            justify="center",
        )
        self._hint.pack(pady=(0, 12))

        self.withdraw()
        self.after(50, self._tick)

    @property
    def is_visible(self) -> bool:
        return self._visible

    def _click_take(self) -> None:
        if self._on_take:
            self._on_take()

    def _click_give(self) -> None:
        if self._on_give:
            self._on_give()

    def _click_stop(self) -> None:
        if self._on_stop_session:
            self._on_stop_session()

    def _click_submit(self) -> None:
        if self._on_submit:
            self._on_submit()

    def _request_close(self) -> None:
        if self._on_close:
            self._on_close()
        else:
            self.hide()

    def show(self) -> None:
        self._visible = True
        self.deiconify()
        self.lift()

    def hide(self) -> None:
        self._visible = False
        self.set_talking(False)
        self.set_video_live(False)
        self.withdraw()

    def set_video_live(self, live: bool) -> None:
        """Start the sitting loop only after dots.tts-mf and MuseTalk 1.5 are ready."""
        enabled = bool(live)

        def apply():
            if enabled == self._video_live:
                return
            self._video_live = enabled
            if enabled:
                self._identity.reload()
            else:
                self._identity.clear_neural_clip()

        try:
            self.after(0, apply)
        except tk.TclError:
            apply()

    def set_talking(self, talking: bool) -> None:
        self._talking = talking

    def set_neural_clip(self, frames, fps=25.0) -> None:
        self._identity.set_neural_clip(frames or [], fps)

    def clear_neural_clip(self) -> None:
        self._identity.clear_neural_clip()

    def set_phase(self, phase: InterviewPhase, extra: str = "") -> None:
        label = phase_label(phase)
        role = role_label(self._active_role) if self._active_role else ""
        prefix = "{} — ".format(role) if role else ""
        self._phase_text = "{}{}{}".format(
            prefix, label, " — {}".format(extra) if extra else ""
        )

    def set_session_running(self, running: bool, role: Optional[AvatarRole] = None) -> None:
        self._running = running
        self._active_role = role if running else None
        take_state = "disabled" if running else "normal"
        give_state = "disabled" if running else "normal"
        stop_state = "normal" if running else "disabled"
        submit_state = "normal" if running else "disabled"
        self._btn_take.config(state=take_state)
        self._btn_give.config(state=give_state)
        self._btn_stop.config(state=stop_state)
        self._btn_submit.config(state=submit_state)
        if running and role is AvatarRole.INTERVIEWER:
            self._btn_take.config(bg="#4f46e5")
            self._btn_give.config(bg="#1f2937")
        elif running and role is AvatarRole.CANDIDATE:
            self._btn_take.config(bg="#1f2937")
            self._btn_give.config(bg="#4f46e5")
        else:
            self._btn_take.config(bg="#1f2937")
            self._btn_give.config(bg="#1f2937")

    def _draw_default_face(self) -> Image.Image:
        img = Image.new("RGB", (FACE_W, FACE_H), "#141820")
        draw = ImageDraw.Draw(img)
        draw.ellipse((90, 70, 390, 430), fill="#c4a574")
        draw.rectangle((40, 360, 440, FACE_H), fill="#1c2433")
        return img

    def _compose_frame(self) -> Image.Image:
        if loading_canvas_active(self._video_live):
            return self._loading_frame()
        custom = self._identity.frame(self._talking)
        if custom is not None:
            return custom
        frame = self._base_image.copy()
        draw = ImageDraw.Draw(frame)
        w, h = frame.size
        eye_h = max(2, int(10 * self._blink))
        for cx, cy in ((int(w * 0.35), int(h * 0.32)), (int(w * 0.65), int(h * 0.32))):
            draw.ellipse((cx - 16, cy - eye_h, cx + 16, cy + eye_h), fill="#1b1b1b")
        mouth_w = int(w * 0.18)
        mouth_h = int(h * 0.03)
        mx, my = int(w * 0.50), int(h * 0.48)
        draw.ellipse(
            (mx - mouth_w, my - mouth_h, mx + mouth_w, my + mouth_h),
            fill="#4a1f24",
        )
        return frame

    def _loading_frame(self) -> Image.Image:
        img = Image.new("RGB", (FACE_W, FACE_H), "#141820")
        draw = ImageDraw.Draw(img)
        msg = "Loading clone"
        bbox = draw.textbbox((0, 0), msg)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(((FACE_W - tw) // 2, (FACE_H - th) // 2), msg, fill="#9aa0a6")
        return img

    def _tick(self) -> None:
        try:
            now = time.time()
            if now >= self._next_blink:
                self._blink = 0.05
                self._next_blink = now + random.uniform(2.8, 5.2)
            elif self._blink < 1.0:
                self._blink = min(1.0, self._blink + 0.25)

            if self._visible:
                rendered = self._compose_frame()
                self._photo = ImageTk.PhotoImage(rendered)
                self._canvas.config(image=self._photo)
                if str(self._status.cget("text")) != self._phase_text:
                    self._status.config(text=self._phase_text)

            self.after(50, self._tick)
        except tk.TclError:
            return
