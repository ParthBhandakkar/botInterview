"""
lipsync_sidecar.py — Overlay client for the MuseTalk 1.5 process.

Overlay .venv never imports torch or MuseTalk. This module only launches
.venv-musetalk / avatar_sidecar.py and reads JPEG frames from disk.
"""

import json
import os
import subprocess
import threading

from PIL import Image

from identity import (
    ensure_identity_dirs,
    musetalk_python,
    musetalk_vendor_dir,
    musetalk_weights_dir,
)


def read_sidecar_json(readline, on_skip=None):
    """Skip vendor prints such as FaceAlignment 'cuda start' until a JSON line."""
    while True:
        line = readline()
        if not line:
            return None
        text = line.strip()
        if not text:
            continue
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            if on_skip:
                on_skip(text)
            continue


def sidecar_command():
    python = musetalk_python()
    if not python or not musetalk_vendor_dir() or not musetalk_weights_dir():
        return None
    return [
        python,
        "-u",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "avatar_sidecar.py"),
    ]


class MuseTalkSidecar:
    """One long-lived MuseTalk process. Overlay-safe: no torch import here."""

    def __init__(self, on_status=print):
        self.on_status = on_status
        self._proc = None
        self._lock = threading.Lock()

    def available(self):
        return sidecar_command() is not None

    def start(self):
        if not self.available():
            return False
        with self._lock:
            return self._ensure_started()

    def render(self, wav_path, out_dir):
        """Drive sitting.avi lips from wav. Returns (pil_frames, fps) or ([], 20)."""
        if not wav_path or not os.path.isfile(wav_path):
            return [], 20
        with self._lock:
            if not self._ensure_started():
                return [], 20
            os.makedirs(out_dir, exist_ok=True)
            request = json.dumps({"wav": wav_path, "out": out_dir}, ensure_ascii=True)
            try:
                self._proc.stdin.write(request + "\n")
                self._proc.stdin.flush()
                payload = read_sidecar_json(
                    self._proc.stdout.readline,
                    on_skip=lambda text: self.on_status("[musetalk] {}".format(text[:240])),
                )
            except Exception as exc:
                self.on_status("[AVATAR] MuseTalk sidecar I/O failed: {}".format(exc))
                self._stop()
                return [], 20
            if payload is None:
                self.on_status("[AVATAR] MuseTalk sidecar exited")
                self._stop()
                return [], 20
            if not payload.get("ok"):
                self.on_status("[AVATAR] MuseTalk: {}".format(payload.get("error")))
                return [], 20
            fps = int(payload.get("fps") or 20)
            frames = _load_jpegs(payload.get("out") or out_dir)
            self.on_status("[AVATAR] MuseTalk 1.5 lips ({} frames)".format(len(frames)))
            return frames, fps

    def _ensure_started(self):
        if self._proc is not None and self._proc.poll() is None:
            return True
        cmd = sidecar_command()
        if not cmd:
            return False
        env = os.environ.copy()
        ensure_identity_dirs()
        env["HF_HOME"] = os.environ.get("HF_HOME", "")
        env["HF_HUB_DISABLE_XET"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        env["LOGURU_COLORIZE"] = "0"
        self.on_status("[AVATAR] Starting MuseTalk 1.5 sidecar (first prepare is slow)")
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
            threading.Thread(target=self._pump_stderr, daemon=True).start()
            payload = read_sidecar_json(
                self._proc.stdout.readline,
                on_skip=lambda text: self.on_status("[musetalk] {}".format(text[:240])),
            )
        except Exception as exc:
            self.on_status("[AVATAR] MuseTalk sidecar start failed: {}".format(exc))
            self._stop()
            return False
        if payload is None:
            self.on_status("[AVATAR] MuseTalk sidecar did not become ready: empty stdout")
            self._stop()
            return False
        if not payload.get("ready"):
            self.on_status("[AVATAR] MuseTalk sidecar: {}".format(payload.get("error")))
            self._stop()
            return False
        self.on_status("[AVATAR] MuseTalk 1.5 ready (MIT realtime lip-sync)")
        return True

    def _pump_stderr(self):
        proc = self._proc
        if proc is None or proc.stderr is None:
            return
        for line in proc.stderr:
            line = line.strip()
            if line:
                self.on_status("[musetalk] {}".format(line[:240]))

    def _stop(self):
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.kill()
        except Exception:
            pass


def _load_jpegs(folder):
    if not folder or not os.path.isdir(folder):
        return []
    names = sorted(
        name for name in os.listdir(folder) if name.lower().endswith(".jpg")
    )
    frames = []
    for name in names:
        path = os.path.join(folder, name)
        try:
            frames.append(Image.open(path).convert("RGB").copy())
        except Exception:
            continue
    return frames
