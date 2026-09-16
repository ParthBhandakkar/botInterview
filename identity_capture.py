"""
identity_capture.py — Guided enrollment (front, idle sitting clip, voice).

Saves into assets/identity/. Live avatar uses the frontal photo, idle clip,
and voice prompt. MuseTalk 1.5 drives lips from sitting.avi plus cloned audio.
You never press Stop: photos are instant; clip and voice stop by themselves.
"""

import os
import threading
import time
import tkinter as tk
import wave
import winsound

import numpy as np
import sounddevice as sd
from PIL import Image, ImageTk

from identity import (
    default_portrait_save_path,
    default_video_save_path,
    default_voice_save_path,
    ensure_identity_dirs,
    _wav_seconds,
)
from identity_script import (
    CLIP_SECONDS,
    MIN_ENROLL_VOICE_SECONDS,
    PAGE_SECONDS,
    PRE_ROLL,
    VOICE_SECONDS,
    full_voice_script,
    page_for_elapsed,
    voice_pages,
)
from mic_source import best_input_device

try:
    import cv2
except ImportError:
    cv2 = None


def open_camera(camera_index=0):
    if cv2 is None:
        raise RuntimeError("OpenCV is not installed. pip install opencv-python-headless")
    cam = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    if not cam.isOpened():
        cam = cv2.VideoCapture(camera_index)
    if not cam.isOpened():
        raise RuntimeError(
            "No webcam found. Save a sitting photo as assets/identity/portrait.jpg"
        )
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    return cam


def bgr_to_pil(frame):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb)


def capture_portrait(save_path=None, camera_index=0, frame=None):
    """Grab a sitting-interview still from the webcam or an already-read frame."""
    save_path = save_path or default_portrait_save_path()
    ensure_identity_dirs()
    if frame is None:
        cam = open_camera(camera_index)
        grabbed = None
        for _ in range(18):
            ok, current = cam.read()
            if ok:
                grabbed = current
            time.sleep(0.04)
        cam.release()
        frame = grabbed
    if frame is None:
        raise RuntimeError("Webcam opened but returned no frame")
    bgr_to_pil(frame).save(save_path, quality=92)
    return save_path


def capture_sitting_video(save_path=None, seconds=CLIP_SECONDS, camera_index=0, fps=12, cam=None):
    """Record a short idle sitting clip so the avatar is you at a desk."""
    save_path = save_path or default_video_save_path()
    ensure_identity_dirs()
    own_cam = cam is None
    if own_cam:
        cam = open_camera(camera_index)
    ok, sample = cam.read()
    if not ok:
        if own_cam:
            cam.release()
        raise RuntimeError("Webcam returned no frame for sitting clip")
    height, width = sample.shape[:2]
    writer = cv2.VideoWriter(
        save_path,
        cv2.VideoWriter_fourcc(*"MJPG"),
        fps,
        (width, height),
    )
    if not writer.isOpened():
        if own_cam:
            cam.release()
        raise RuntimeError("Could not write sitting.avi")
    writer.write(sample)
    deadline = time.time() + seconds
    interval = 1.0 / float(fps)
    while time.time() < deadline:
        ok, frame = cam.read()
        if ok:
            writer.write(frame)
        time.sleep(interval)
    writer.release()
    if own_cam:
        cam.release()
    return save_path


def voice_input_settings(samplerate=16000):
    """best_input_device() returns one row, not a list of rows."""
    picked = best_input_device()
    if not picked:
        return None, samplerate
    _score, device, _name, _host, _max_ch, native_rate = picked
    return device, int(native_rate or samplerate)


def trim_pcm_silence(pcm, rate, floor=400, window_ms=30, pad_sec=0.12):
    """Drop leading/trailing quiet so the first seconds of the clone prompt are speech."""
    samples = np.asarray(pcm).reshape(-1)
    if samples.size < int(rate * 0.6):
        return samples
    win = max(1, int(rate * window_ms / 1000.0))
    energy = np.convolve(np.abs(samples.astype(np.int32)), np.ones(win) / win, mode="same")
    voiced = energy > floor
    if not np.any(voiced):
        return samples
    start = int(np.argmax(voiced))
    end = int(len(voiced) - np.argmax(voiced[::-1]))
    pad = int(rate * pad_sec)
    start = max(0, start - pad)
    end = min(len(samples), end + pad)
    trimmed = samples[start:end]
    if trimmed.size < int(rate * 5.2):
        return samples
    return trimmed


def voice_file_is_long_enough(min_seconds=MIN_ENROLL_VOICE_SECONDS):
    path = default_voice_save_path()
    if not os.path.isfile(path):
        return False
    seconds = _wav_seconds(path)
    return seconds is not None and seconds >= min_seconds


def first_incomplete_step():
    """Skip finished steps. A short older voice.wav still counts as missing."""
    if not os.path.isfile(default_portrait_save_path()):
        return 1
    if not os.path.isfile(default_video_save_path()):
        return 2
    if not voice_file_is_long_enough():
        return 3
    return 4


def capture_voice(save_path=None, seconds=VOICE_SECONDS, samplerate=16000):
    """Record an English clip for dots.tts cloning."""
    save_path = save_path or default_voice_save_path()
    ensure_identity_dirs()
    device, rate = voice_input_settings(samplerate)
    frames = int(seconds * rate)
    recorded = sd.rec(
        frames=frames,
        samplerate=rate,
        channels=1,
        dtype="int16",
        device=device,
    )
    sd.wait()
    pcm = trim_pcm_silence(np.asarray(recorded).reshape(-1), rate)
    with wave.open(save_path, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm.tobytes())
    return save_path


class EnrollmentApp:
    """Front photo, idle clip, then paged voice script."""

    def __init__(self):
        ensure_identity_dirs()
        self.root = tk.Tk()
        self.root.title("Enroll your sitting identity — 3 steps")
        self.root.geometry("860x900+60+20")
        self.root.configure(bg="#111111")
        self.root.attributes("-topmost", True)
        self._cam = None
        self._photo = None
        self._busy = False
        self._pause_preview = False
        self._last_bgr = None
        self._step = first_incomplete_step()
        self._timer_job = None
        self._page_index = 0
        self._title = tk.StringVar()
        self._how = tk.StringVar()
        self._now = tk.StringVar(value="A live camera preview should appear below.")
        self._timer = tk.StringVar(value="")
        self._progress = tk.StringVar()
        tk.Label(
            self.root, textvariable=self._title, bg="#111111", fg="#f3f4f6",
            font=("Segoe UI", 14, "bold"),
        ).pack(pady=(12, 2), padx=16)
        tk.Label(
            self.root, textvariable=self._how, bg="#111111", fg="#d1d5db",
            wraplength=820, justify="left", font=("Segoe UI", 10),
        ).pack(pady=4, padx=16)
        self._script = tk.Label(
            self.root, text="", bg="#1f2937", fg="#fde68a", wraplength=800,
            justify="left", font=("Segoe UI", 11), padx=12, pady=8,
        )
        self._preview = tk.Label(self.root, bg="#000000")
        self._preview.pack(pady=6)
        tk.Label(
            self.root, textvariable=self._timer, bg="#111111", fg="#fbbf24",
            font=("Segoe UI", 28, "bold"),
        ).pack()
        tk.Label(
            self.root, textvariable=self._now, bg="#111111", fg="#93c5fd",
            wraplength=820, font=("Segoe UI", 11),
        ).pack(pady=4, padx=16)
        self._btn = tk.Button(
            self.root, command=self._on_primary, padx=16, pady=8,
            font=("Segoe UI", 11, "bold"),
        )
        self._btn.pack(pady=8)
        tk.Label(
            self.root, textvariable=self._progress, bg="#111111", fg="#9ca3af",
            font=("Segoe UI", 9),
        ).pack(pady=(0, 10))
        self._open_cam()
        self._show_step()
        self.root.after(800, lambda: self.root.attributes("-topmost", False))
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.after(40, self._tick)

    def _log(self, line):
        print(line, flush=True)
        self._now.set(line)

    def _mark(self, path):
        return "done" if os.path.isfile(path) else "missing"

    def _show_step(self):
        voice = "done" if voice_file_is_long_enough() else "missing"
        self._progress.set(
            "Saved — front: {} | idle: {} | voice: {}".format(
                self._mark(default_portrait_save_path()),
                self._mark(default_video_save_path()),
                voice,
            )
        )
        self._script.pack_forget()
        self._timer.set("")
        if self._step == 1:
            self._title.set("Step 1 of 3 — Front sitting photo")
            self._how.set(
                "Sit at your desk like a Zoom interview. Look straight at the camera. "
                "Head and shoulders in the frame. Click when the preview looks right. "
                "The photo is taken immediately."
            )
            self._btn.config(text="Take front photo now", state="normal")
            self._log("Step 1: face the camera, then click Take front photo now.")
            return
        if self._step == 2:
            self._title.set("Step 2 of 3 — Idle sitting clip ({} seconds)".format(CLIP_SECONDS))
            self._how.set(
                "Stay in the same frontal pose. You may blink. Do not talk and do not look down. "
                "Click, wait for 3-2-1, then HOLD STILL. Recording stops by itself. "
                "MuseTalk 1.5 uses this clip as the live face."
            )
            self._btn.config(text="I am posed — start the 8s clip", state="normal")
            self._log("Step 2: click when posed. After 3-2-1, hold still until the timer hits 0.")
            return
        if self._step == 3:
            self._title.set("Step 3 of 3 — Voice clone ({} seconds, 4 paragraphs)".format(
                VOICE_SECONDS
            ))
            self._how.set(
                "Wear your headset mic. After the beep, read the yellow paragraph in your "
                "normal speaking voice. When the paragraph changes, read the new one. "
                "Keep going until 0. dots.tts-mf clones timbre from the first ~10 seconds."
            )
            self._page_index = 0
            self._show_voice_page()
            self._script.pack(pady=6, padx=16, fill="x", before=self._preview)
            self._btn.config(
                text="Headset on — start the {}s voice".format(VOICE_SECONDS),
                state="normal",
            )
            self._log("Step 3: click when ready. After beep, read each yellow paragraph until 0.")
            print("Full script (also shown one paragraph at a time):", flush=True)
            print(full_voice_script(), flush=True)
            return
        self._title.set("All 3 steps saved")
        self._how.set(
            "Close this window, then start the overlay with:  python main_overlay.py --give"
        )
        self._btn.config(text="Close enrollment", state="normal")
        self._log("Enrollment complete. Close this window, then run python main_overlay.py --give")

    def _show_voice_page(self):
        pages = voice_pages()
        index = max(0, min(len(pages) - 1, self._page_index))
        self._script.config(
            text="Read this out loud (paragraph {} of {}):\n{}".format(
                index + 1, len(pages), pages[index]
            )
        )

    def _on_voice_elapsed(self, elapsed):
        nxt = page_for_elapsed(elapsed)
        if nxt != self._page_index:
            self._page_index = nxt
            self._show_voice_page()

    def _on_primary(self):
        if self._busy:
            return
        if self._step == 1:
            self._take_photo()
            return
        if self._step == 2:
            self._start_clip()
            return
        if self._step == 3:
            self._start_voice()
            return
        self._close()

    def _open_cam(self):
        if cv2 is None:
            self._log("OpenCV missing. pip install opencv-python-headless")
            return
        try:
            self._cam = open_camera()
            self._log("Camera on. Complete the step shown above.")
        except Exception as exc:
            self._log(str(exc))

    def _tick(self):
        if self._cam is not None and not self._pause_preview:
            ok, frame = self._cam.read()
            if ok:
                self._last_bgr = frame
                preview = bgr_to_pil(frame).resize((640, 360))
                self._photo = ImageTk.PhotoImage(preview)
                self._preview.config(image=self._photo)
        self.root.after(40, self._tick)

    def _take_photo(self):
        if self._last_bgr is None:
            self._log("Wait until you see yourself in the preview, then click again.")
            return
        try:
            path = capture_portrait(save_path=default_portrait_save_path(), frame=self._last_bgr)
        except Exception as exc:
            self._log(str(exc))
            return
        nxt = self._step + 1
        self._log("Photo saved.")
        print("Saved", path, flush=True)
        self._step = nxt
        self._show_step()

    def _start_clip(self):
        if self._cam is None:
            self._log("No camera. Cannot record the idle clip.")
            return
        self._busy = True
        self._btn.config(state="disabled")
        self._preroll("CLIP STARTS IN", self._record_clip)

    def _record_clip(self):
        self._pause_preview = True
        self._run_clock(CLIP_SECONDS, "HOLD STILL — stops by itself in")
        self._log("Recording idle clip. Blink if you need to. Do not talk. Do not click Stop.")

        def work():
            try:
                path = capture_sitting_video(cam=self._cam, seconds=CLIP_SECONDS)
                msg = "Idle clip saved. Next: voice clone."
                print("Saved", path, flush=True)
                nxt = 3
            except Exception as exc:
                msg = str(exc)
                nxt = 2
            self.root.after(0, lambda: self._finish_capture(msg, nxt, unpause=True))

        threading.Thread(target=work, daemon=True).start()

    def _start_voice(self):
        self._busy = True
        self._btn.config(state="disabled")
        self._preroll("SPEAK AFTER BEEP IN", self._record_voice)

    def _record_voice(self):
        try:
            winsound.Beep(880, 220)
        except Exception:
            pass
        self._page_index = 0
        self._show_voice_page()
        self._run_clock(
            VOICE_SECONDS,
            "SPEAK NOW — keep reading until",
            on_elapsed=self._on_voice_elapsed,
        )
        self._log("Beep. Read the yellow paragraph. When it changes, read the new one.")

        def work():
            try:
                path = capture_voice(seconds=VOICE_SECONDS)
                msg = "Voice saved. All 3 steps are done."
                print("Saved", path, flush=True)
                nxt = 4
            except Exception as exc:
                msg = str(exc)
                nxt = 3
            self.root.after(0, lambda: self._finish_capture(msg, nxt, unpause=False))

        threading.Thread(target=work, daemon=True).start()

    def _preroll(self, label, then):
        remaining = [PRE_ROLL]

        def tick():
            if remaining[0] <= 0:
                then()
                return
            self._timer.set("{} {}".format(label, remaining[0]))
            print("{} {}".format(label, remaining[0]), flush=True)
            remaining[0] -= 1
            self._timer_job = self.root.after(1000, tick)

        tick()

    def _run_clock(self, seconds, label, on_elapsed=None):
        remaining = [seconds]

        def tick():
            elapsed = seconds - remaining[0]
            if remaining[0] <= 0:
                self._timer.set("Saving...")
                return
            self._timer.set("{} {}".format(label, remaining[0]))
            if on_elapsed is not None:
                on_elapsed(elapsed)
            remaining[0] -= 1
            self._timer_job = self.root.after(1000, tick)

        tick()

    def _finish_capture(self, msg, next_step, unpause):
        if unpause:
            self._pause_preview = False
        self._busy = False
        self._step = next_step
        self._log(msg)
        self._show_step()

    def _close(self):
        if self._timer_job is not None:
            try:
                self.root.after_cancel(self._timer_job)
            except Exception:
                pass
        if self._cam is not None:
            self._cam.release()
            self._cam = None
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def _print_console_guide():
    print("", flush=True)
    print("============================================================", flush=True)
    print("Identity enrollment — a window should open in front.", flush=True)
    print("3 steps. You never press Stop. Timers stop by themselves.", flush=True)
    print("  1. Front photo: sit, look at camera, click Take front photo now.", flush=True)
    print("  2. Idle clip: click, wait 3-2-1, hold still for 8 seconds.", flush=True)
    print("  3. Voice: click, wait 3-2-1 + beep, then read 4 yellow paragraphs", flush=True)
    print("     for {} seconds (the text changes every {}s).".format(
        VOICE_SECONDS, PAGE_SECONDS
    ), flush=True)
    print("dots.tts clones tone from the first ~10 seconds; MuseTalk uses sitting.avi.", flush=True)
    print("============================================================", flush=True)


if __name__ == "__main__":
    _print_console_guide()
    try:
        EnrollmentApp().run()
    except Exception as exc:
        print("Enrollment window failed:", exc, flush=True)
        raise
