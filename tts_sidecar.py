"""
tts_sidecar.py — dots.tts worker in .venv-dots (not the overlay venv).

dots.tts needs torch>=2.8 and numpy 2. The overlay never imports them.
This process keeps the 2B MeanFlow checkpoint loaded and accepts one JSON line
per request on stdin.
"""

import base64
import json
import os
import subprocess
import sys
import threading

from identity import (
    dots_clone_voice_path,
    dots_local_dir,
    dots_python,
    ensure_identity_dirs,
)
from speech_text import clip_spoken_text

# Hard ceiling so a runaway decode cannot return to 90s monologues.
# Per request we use generate_patch_budget() so a short answer is not 31s.
MAX_GENERATE_LENGTH = 256
PATCHES_PER_SECOND = 6.3


def speech_seconds(text, wps=2.5, pad=0.8, min_s=2.0, max_s=18.0):
    """Spoken duration used to size MeanFlow decode. Tight so Hello is not 40s of GPU."""
    words = len((text or "").split())
    return max(min_s, min(max_s, words / float(wps) + pad))


def generate_patch_budget(text, prompt_patches=0):
    payload = int(speech_seconds(text) * PATCHES_PER_SECOND) + 8
    return min(MAX_GENERATE_LENGTH, max(40, int(prompt_patches) + payload))


def sidecar_command():
    python = dots_python()
    weights = dots_local_dir()
    if not python or not weights:
        return None
    return [python, "-u", os.path.abspath(__file__)]


class DotsSidecar:
    """One long-lived dots.tts process. Overlay-safe: no torch import here."""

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

    def generate(self, text, wav_path):
        text = clip_spoken_text(text)
        if not text or not self.available():
            return False
        with self._lock:
            if not self._ensure_started():
                return False
            request = json.dumps(
                {
                    "text": text,
                    "out": wav_path,
                    "max_patches": generate_patch_budget(text),
                },
                ensure_ascii=True,
            )
            try:
                self._proc.stdin.write(request + "\n")
                self._proc.stdin.flush()
                line = self._proc.stdout.readline()
            except Exception as exc:
                self.on_status("[AVATAR] dots.tts sidecar I/O failed: {}".format(exc))
                self._stop()
                return False
            if not line:
                self.on_status("[AVATAR] dots.tts sidecar exited")
                self._stop()
                return False
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                self.on_status("[AVATAR] dots.tts sidecar sent non-JSON")
                return False
            if not payload.get("ok"):
                self.on_status("[AVATAR] dots.tts: {}".format(payload.get("error")))
                return False
            return os.path.isfile(wav_path) and os.path.getsize(wav_path) > 1000

    def stream(self, text, on_chunk):
        """Yield PCM chunks from generate_stream. on_chunk(pcm_bytes, sample_rate)."""
        text = clip_spoken_text(text)
        if not text or not self.available():
            return False
        with self._lock:
            if not self._ensure_started():
                return False
            request = json.dumps(
                {
                    "text": text,
                    "stream": True,
                    "max_patches": generate_patch_budget(text),
                },
                ensure_ascii=True,
            )
            try:
                self._proc.stdin.write(request + "\n")
                self._proc.stdin.flush()
            except Exception as exc:
                self.on_status("[AVATAR] dots.tts sidecar I/O failed: {}".format(exc))
                self._stop()
                return False
            while True:
                try:
                    line = self._proc.stdout.readline()
                except Exception as exc:
                    self.on_status("[AVATAR] dots.tts sidecar I/O failed: {}".format(exc))
                    self._stop()
                    return False
                if not line:
                    self.on_status("[AVATAR] dots.tts sidecar exited")
                    self._stop()
                    return False
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                chunk_b64 = payload.get("chunk")
                if chunk_b64:
                    pcm = base64.b64decode(chunk_b64)
                    on_chunk(pcm, int(payload.get("sr") or 48000))
                if payload.get("ok"):
                    return True
                if payload.get("ok") is False:
                    self.on_status("[AVATAR] dots.tts: {}".format(payload.get("error")))
                    return False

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
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["LOGURU_COLORIZE"] = "0"
        env["PYTHONUNBUFFERED"] = "1"
        self.on_status("[AVATAR] Starting dots.tts sidecar (2B MeanFlow, first load is slow)")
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
            ready = self._proc.stdout.readline()
        except Exception as exc:
            self.on_status("[AVATAR] dots.tts sidecar start failed: {}".format(exc))
            self._stop()
            return False
        try:
            payload = json.loads(ready)
        except (json.JSONDecodeError, TypeError, ValueError):
            self.on_status(
                "[AVATAR] dots.tts sidecar did not become ready: {}".format(
                    (ready or "").strip() or "empty stdout"
                )
            )
            self._stop()
            return False
        if not payload.get("ready"):
            self.on_status("[AVATAR] dots.tts sidecar: {}".format(payload.get("error")))
            self._stop()
            return False
        self.on_status("[AVATAR] dots.tts-mf ready (Apache-2.0 SOTA clone)")
        return True

    def _pump_stderr(self):
        proc = self._proc
        if proc is None or proc.stderr is None:
            return
        for line in proc.stderr:
            line = line.strip()
            if line:
                self.on_status("[dots.tts] {}".format(line[:240]))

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


def _worker():
    ensure_identity_dirs()
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["LOGURU_COLORIZE"] = "0"
    weights = dots_local_dir()
    if not weights:
        print(json.dumps({"ready": False, "error": "missing models/dots-tts-mf"}), flush=True)
        return
    try:
        import soundfile as sf
        from dots_tts.runtime import DotsTtsRuntime
    except Exception as exc:
        print(json.dumps({"ready": False, "error": str(exc)}), flush=True)
        return
    try:
        runtime = DotsTtsRuntime.from_pretrained(
            weights,
            precision="bfloat16",
            max_generate_length=MAX_GENERATE_LENGTH,
            vocoder_merge_steps=1,
        )
    except Exception as exc:
        print(json.dumps({"ready": False, "error": str(exc)}), flush=True)
        return
    prompt_audio = dots_clone_voice_path()
    warm = {"text": "Hi.", "num_steps": 4, "language": "EN"}
    if prompt_audio:
        warm["prompt_audio_path"] = prompt_audio
    try:
        runtime.max_generate_length = 48
        for _chunk in runtime.generate_stream(**warm):
            pass
    except Exception:
        try:
            runtime.generate(**warm)
        except Exception:
            pass
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
            text = clip_spoken_text(request.get("text") or "")
            out = request.get("out")
            stream = bool(request.get("stream"))
            if not text:
                raise ValueError("text is required")
            if not stream and not out:
                raise ValueError("text and out are required")
            # Continuation cloning concatenates enrollment transcript + answer and
            # then fills the whole patch budget, so you hear the old Stella/beige
            # take first. X-vector clone uses only timbre from voice_dots_prompt.wav.
            budget = int(request.get("max_patches") or generate_patch_budget(text))
            runtime.max_generate_length = min(MAX_GENERATE_LENGTH, max(40, budget))
            kwargs = {"text": text, "num_steps": 4, "language": "EN"}
            if prompt_audio:
                kwargs["prompt_audio_path"] = prompt_audio
            if stream:
                sample_rate = int(getattr(runtime, "sample_rate", 48000) or 48000)
                for chunk in runtime.generate_stream(**kwargs):
                    audio = chunk.detach().float().cpu().contiguous().view(-1).numpy()
                    pcm = (audio * 32767.0).clip(-32768, 32767).astype("int16").tobytes()
                    if not pcm:
                        continue
                    print(
                        json.dumps(
                            {
                                "chunk": base64.b64encode(pcm).decode("ascii"),
                                "sr": sample_rate,
                            }
                        ),
                        flush=True,
                    )
                print(json.dumps({"ok": True, "sr": sample_rate}), flush=True)
                continue
            result = runtime.generate(**kwargs)
            audio = result["audio"].float().cpu().squeeze().numpy()
            sf.write(out, audio, int(result["sample_rate"]))
            print(
                json.dumps(
                    {
                        "ok": True,
                        "out": out,
                        "seconds": round(float(audio.shape[-1]) / float(result["sample_rate"]), 3),
                    }
                ),
                flush=True,
            )
        except Exception as exc:
            print(json.dumps({"ok": False, "error": str(exc)}), flush=True)


if __name__ == "__main__":
    _worker()
