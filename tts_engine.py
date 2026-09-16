"""
tts_engine.py — Overlay TTS: dots.tts-mf clone plus MuseTalk 1.5 lips.

dots.tts runs in .venv-dots. MuseTalk runs in .venv-musetalk.
The overlay never imports torch, dots.tts, or MuseTalk.
There is no Windows SAPI path. If either sidecar is down, speech is skipped.
"""

import os
import queue
import shutil
import tempfile
import threading
import wave

from identity import ensure_identity_dirs
from lipsync_sidecar import MuseTalkSidecar
from pcm_player import PcmCollector, play_pcm, stop_playback
from speech_text import clip_spoken_text
from tts_sidecar import DotsSidecar, speech_seconds


def speech_in_flight(pending, speaking, queue_empty, pcm_empty):
    """True while a line is queued, decoding, rendering lips, or playing."""
    return pending > 0 or speaking or not queue_empty or not pcm_empty


class TTSEngine:
    """Background speaker. Callbacks run from the worker thread."""

    def __init__(self, on_start=None, on_end=None, on_status=None, on_frames=None):
        self.on_start = on_start
        self.on_end = on_end
        self.on_status = on_status or print
        self.on_frames = on_frames
        self._queue = queue.Queue()
        self._pcm_q = queue.Queue()
        self._pending = 0
        self._pending_lock = threading.Lock()
        self._speaking = False
        self._ready = threading.Event()
        self._dots = None
        self._lips = None
        self._start_lock = threading.Lock()
        self._threads_started = False
        self._thread = None
        self._play_thread = None

    @property
    def is_speaking(self) -> bool:
        with self._pending_lock:
            pending = self._pending
        return speech_in_flight(
            pending,
            self._speaking,
            self._queue.empty(),
            self._pcm_q.empty(),
        )

    @property
    def is_ready(self) -> bool:
        return self._ready.is_set()

    @property
    def speech_enabled(self) -> bool:
        """True only after dots.tts-mf and MuseTalk 1.5 both started."""
        if not self._ready.is_set():
            return False
        return self._dots is not None and self._lips is not None

    def ensure_started(self) -> None:
        """Load dots.tts and MuseTalk. Overlay-only mode never calls this."""
        with self._start_lock:
            if self._threads_started:
                return
            self._threads_started = True
            self._thread = threading.Thread(
                target=self._worker, daemon=True, name="AvatarTTS"
            )
            self._play_thread = threading.Thread(
                target=self._play_worker, daemon=True, name="AvatarTTSPlay"
            )
            self._thread.start()
            self._play_thread.start()

    def wait_ready(self, timeout=180) -> bool:
        self.ensure_started()
        return self._ready.wait(timeout)

    def has_queued_speech(self) -> bool:
        with self._pending_lock:
            pending = self._pending
        return speech_in_flight(
            pending,
            False,
            self._queue.empty(),
            self._pcm_q.empty(),
        )

    def speak(self, text: str) -> None:
        cleaned = clip_spoken_text(text)
        if not cleaned:
            return
        with self._pending_lock:
            self._pending += 1
        self.ensure_started()
        self._queue.put(cleaned)

    def stop(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        while True:
            try:
                self._pcm_q.get_nowait()
            except queue.Empty:
                break
        with self._pending_lock:
            self._pending = 0
        self._speaking = False
        stop_playback()

    def _worker(self) -> None:
        ensure_identity_dirs()
        self._dots = DotsSidecar(self.on_status)
        if self._dots.available() and self._dots.start():
            self.on_status("[AVATAR] Voice backend: dots.tts-mf")
        else:
            self._dots = None
            self.on_status(
                "[AVATAR] dots.tts-mf is required. Run setup_dots.bat. Speech disabled."
            )
        self._lips = MuseTalkSidecar(self.on_status)
        if self._lips.available() and self._lips.start():
            self.on_status("[AVATAR] Face backend: MuseTalk 1.5")
        else:
            self._lips = None
            self.on_status(
                "[AVATAR] MuseTalk 1.5 is required. Run setup_musetalk.bat. Speech disabled."
            )
        self._ready.set()
        while True:
            text = self._queue.get()
            if text is None:
                break
            self._speaking = True
            queued = False
            try:
                if self._dots is None or self._lips is None:
                    self.on_status("[AVATAR] Skipping speech: dots.tts-mf and MuseTalk 1.5 are required")
                else:
                    clip = self._collect_pcm(text)
                    if not clip:
                        self.on_status("[AVATAR] dots.tts produced no audio; skipped")
                    else:
                        pcm, sr = clip
                        frames, fps = self._lipsync_frames(pcm, sr)
                        if not frames:
                            self.on_status("[AVATAR] MuseTalk produced no frames; skipped")
                        else:
                            self._pcm_q.put((pcm, sr, frames, fps))
                            queued = True
            except Exception as exc:
                self.on_status("[AVATAR] TTS error: {}".format(exc))
            if not queued:
                self._finish_one_pending()

    def _play_worker(self) -> None:
        while True:
            item = self._pcm_q.get()
            if item is None:
                break
            pcm, sr, frames, fps = item
            self._speaking = True
            if frames and self.on_frames:
                try:
                    self.on_frames(frames, fps)
                except Exception:
                    pass
            if self.on_start:
                try:
                    self.on_start()
                except Exception:
                    pass
            try:
                play_pcm(pcm, sr)
            except Exception as exc:
                self.on_status("[AVATAR] Playback error: {}".format(exc))
            if self.on_frames:
                try:
                    self.on_frames([], fps)
                except Exception:
                    pass
            self._finish_one_pending()

    def _finish_one_pending(self) -> None:
        with self._pending_lock:
            self._pending = max(0, self._pending - 1)
            idle = self._pending == 0
        if not idle:
            return
        self._speaking = False
        if self.on_end:
            try:
                self.on_end()
            except Exception:
                pass

    def _collect_pcm(self, text):
        if self._dots is None:
            return None
        collector = PcmCollector()
        try:
            streamed = self._dots.stream(text, collector.push)
        except Exception as exc:
            self.on_status("[AVATAR] Stream TTS failed: {}".format(exc))
            streamed = False
        pcm = b"".join(collector.chunks)
        if streamed and len(pcm) > 1000:
            self.on_status(
                "[AVATAR] Voice ready via dots ({} KB)".format(len(pcm) // 1024)
            )
            return pcm, collector.sr
        return None

    def _lipsync_frames(self, pcm, sr):
        if self._lips is None:
            return [], 20
        handle, wav_path = tempfile.mkstemp(suffix=".wav")
        os.close(handle)
        out_dir = tempfile.mkdtemp(prefix="musetalk_")
        try:
            _write_wav(wav_path, pcm, 1, 2, sr)
            frames, fps = self._lips.render(wav_path, out_dir)
            return frames, fps
        except Exception as exc:
            self.on_status("[AVATAR] MuseTalk render failed: {}".format(exc))
            return [], 20
        finally:
            try:
                os.remove(wav_path)
            except OSError:
                pass
            shutil.rmtree(out_dir, ignore_errors=True)


def expected_speech_seconds(text, wps=2.5, pad=0.8, min_s=2.0, max_s=18.0):
    """Upper bound for playback; kept in sync with sidecar speech_seconds()."""
    return speech_seconds(text, wps=wps, pad=pad, min_s=min_s, max_s=max_s)


def _write_wav(path, pcm, channels, width, rate):
    with wave.open(path, "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(width)
        handle.setframerate(rate)
        handle.writeframes(pcm)
