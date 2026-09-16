"""
loopback_source.py — Capture interviewer audio without the mouth mic.

Bluetooth calls play through Hands-Free, so headphone WASAPI loopback
is often silence. Prefer Windows process loopback of other apps, then
callback WASAPI speaker loopback, then the headset mic.
"""

import queue

import pyaudiowpatch as p_audio
import speech_recognition as sr

from mic_source import SoundDeviceMicrophone
from pcm_queue import QueuedMonoReader
from process_loopback import ProcessLoopbackSource

SKIP_LOOPBACK_PARTS = ("lg tv", "spdif", "digital output")


def is_loopback_entry(dev):
    name = dev.get("name") or ""
    return bool(dev.get("isLoopbackDevice")) or "[Loopback]" in name


def score_loopback_entry(dev, default_speaker_name=""):
    """Higher is better. Negative means skip."""
    if int(dev.get("maxInputChannels") or 0) < 1:
        return -1
    if not is_loopback_entry(dev):
        return -1
    name = (dev.get("name") or "").lower()
    if any(part in name for part in SKIP_LOOPBACK_PARTS):
        return -1
    score = 10
    speaker = (default_speaker_name or "").lower()
    if speaker and speaker in name:
        score += 100
    if "wh-1000" in name or "xm4" in name:
        score += 50
    if "hands-free" in name:
        if "hands-free" in speaker:
            score += 20
        else:
            score -= 30
    if "broadcast" in name and "broadcast" not in speaker:
        score -= 20
    return score


def pick_loopback_device(devices, default_speaker_name=""):
    ranked = []
    for dev in devices or ():
        score = score_loopback_entry(dev, default_speaker_name)
        if score < 0:
            continue
        ranked.append((score, int(dev.get("index") or 0), dev))
    if not ranked:
        return None
    ranked.sort(key=lambda row: row[0], reverse=True)
    return ranked[0][2]


class WasapiLoopbackSource(sr.AudioSource):
    """SpeechRecognition-compatible WASAPI loopback of the default headphones."""

    def __init__(self, chunk_size=2048):
        self.CHUNK = chunk_size
        self.SAMPLE_WIDTH = 2
        self.SAMPLE_RATE = 48000
        self.stream = None
        self.device_name = ""
        self.kind = "LOOPBACK"
        self._pa = None
        self._raw = None
        self._channels = 2

    def __enter__(self):
        self._pa = p_audio.PyAudio()
        try:
            speaker = _default_wasapi_speaker_name(self._pa)
            devices = _list_loopback_devices(self._pa)
            info = pick_loopback_device(devices, speaker)
            if not info:
                raise RuntimeError("No WASAPI loopback device")
            name = info.get("name") or "speakers"
            if "[loopback]" not in name.lower():
                name = "{} [loopback]".format(name)
            self.device_name = name
            self.SAMPLE_RATE = int(info.get("defaultSampleRate") or 48000)
            self._channels = max(1, int(info.get("maxInputChannels") or 2))
            chunks = queue.Queue(maxsize=32)

            def on_audio(in_data, frame_count, time_info, status):
                del frame_count, time_info, status
                if in_data:
                    try:
                        chunks.put_nowait(in_data)
                    except queue.Full:
                        try:
                            chunks.get_nowait()
                        except queue.Empty:
                            pass
                        try:
                            chunks.put_nowait(in_data)
                        except queue.Full:
                            pass
                return (None, p_audio.paContinue)

            raw = self._pa.open(
                format=p_audio.paInt16,
                channels=self._channels,
                rate=self.SAMPLE_RATE,
                input=True,
                input_device_index=int(info["index"]),
                frames_per_buffer=self.CHUNK,
                stream_callback=on_audio,
            )
            self._raw = raw
            try:
                raw.start_stream()
            except Exception:
                pass
            self.stream = QueuedMonoReader(chunks, self._channels, self.CHUNK)
            return self
        except Exception:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, exc_type, exc_value, traceback):
        self.stream = None
        raw = self._raw
        self._raw = None
        if raw is not None:
            try:
                raw.stop_stream()
            except Exception:
                pass
            try:
                raw.close()
            except Exception:
                pass
        pa = self._pa
        self._pa = None
        if pa is not None:
            try:
                pa.terminate()
            except Exception:
                pass


class QuestionCapture:
    """Prefer process loopback (meeting apps), then speaker loopback, then mic."""

    def __init__(self):
        self._inner = None

    def __enter__(self):
        errors = []
        for name, factory in (
            ("ProcessLoopbackSource", ProcessLoopbackSource),
            ("WasapiLoopbackSource", WasapiLoopbackSource),
        ):
            try:
                source = factory()
                source.__enter__()
                self._inner = source
                if errors:
                    source.capture_warnings = errors
                return source
            except Exception as exc:
                errors.append("{}: {}".format(name, exc))
        source = SoundDeviceMicrophone()
        source.__enter__()
        source.loopback_error = " | ".join(errors) or "unknown"
        self._inner = source
        return source

    def __exit__(self, exc_type, exc_value, traceback):
        inner = self._inner
        self._inner = None
        if inner is not None:
            inner.__exit__(exc_type, exc_value, traceback)


def _default_wasapi_speaker_name(pa):
    wasapi = pa.get_host_api_info_by_type(p_audio.paWASAPI)
    info = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
    return info.get("name") or ""


def _list_loopback_devices(pa):
    rows = []
    try:
        for item in pa.get_loopback_device_info_generator():
            rows.append(item)
    except Exception:
        rows = []
    if rows:
        return rows
    for index in range(pa.get_device_count()):
        try:
            dev = pa.get_device_info_by_index(index)
        except Exception:
            continue
        if is_loopback_entry(dev):
            rows.append(dev)
    return rows
