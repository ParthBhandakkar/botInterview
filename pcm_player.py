"""
pcm_player.py — Play collected int16 PCM (overlay venv).

dots.tts MeanFlow on this GPU is slower than realtime (RTF ~1.7). Collect the
sentence, then play it in one pass.
"""

import numpy as np
import sounddevice as sd

from mic_source import best_output_device


class PcmCollector:
    """Gather sidecar chunks. Playback happens once in play()."""

    def __init__(self):
        self.chunks = []
        self.sr = 48000
        self.bytes_in = 0
        self.bytes_out = 0
        self._failed = False

    def push(self, pcm, sr):
        if not pcm or self._failed:
            return
        if sr:
            self.sr = int(sr)
        self.chunks.append(pcm)
        self.bytes_in += len(pcm)

    def play(self):
        pcm = b"".join(self.chunks)
        self.chunks = []
        if len(pcm) < 1000:
            return
        self.bytes_out = play_pcm(pcm, self.sr)

    def close(self):
        if not self._failed:
            self.play()


def output_device_index():
    row = best_output_device()
    return row[1] if row else None


def play_pcm(pcm, sr):
    samples = np.frombuffer(pcm, dtype=np.int16)
    try:
        sd.play(samples, samplerate=sr, device=output_device_index(), blocking=True)
    finally:
        try:
            sd.stop()
        except Exception:
            pass
    return len(pcm)


def stop_playback():
    try:
        sd.stop()
    except Exception:
        pass
