"""
mic_source.py — SpeechRecognition-compatible microphone via sounddevice.

PyAudio/MME/WASAPI fail here while NVIDIA Broadcast holds exclusive access
(PortAudio -9999 / WASAPI access denied). Windows WDM-KS still captures the
Bluetooth headset Hands-Free mic, but only through a callback stream — the
blocking PortAudio API is not supported on WDM-KS.
"""

import audioop
import queue
import time

import sounddevice as sd
import speech_recognition as sr


SKIP_NAME_PARTS = ("stereo mix", "loopback", "what u hear")


def score_input_device(name, host, max_input_channels):
    """Higher score is tried first. Negative means skip."""
    if max_input_channels < 1:
        return -1
    name_l = (name or "").lower()
    host_l = (host or "").lower()
    if any(part in name_l for part in SKIP_NAME_PARTS):
        return -1
    score = 0
    if "wdm-ks" in host_l or "wdmks" in host_l:
        score += 50
    if "wh-1000" in name_l or "xm4" in name_l:
        score += 100
    if "hands-free" in name_l or "headset" in name_l:
        score += 40
    if "rtx-audio" in name_l:
        score += 25
    if "broadcast" in name_l and "microphone" in name_l:
        score += 15
    if "microphone" in name_l:
        score += 5
    return score


def list_scored_input_devices():
    """Return (score, index, name, host, channels, sample_rate) high score first."""
    hostapis = sd.query_hostapis()
    rows = []
    for index, device in enumerate(sd.query_devices()):
        host = hostapis[device["hostapi"]]["name"]
        channels = int(device.get("max_input_channels") or 0)
        score = score_input_device(device.get("name", ""), host, channels)
        if score < 0:
            continue
        rate = int(device.get("default_samplerate") or 16000)
        rows.append((score, index, device.get("name", ""), host, channels, rate))
    rows.sort(key=lambda row: row[0], reverse=True)
    return rows


def list_scored_output_devices():
    """Return (score, index, name, host, channels, sample_rate) high score first."""
    hostapis = sd.query_hostapis()
    rows = []
    for index, device in enumerate(sd.query_devices()):
        host = hostapis[device["hostapi"]]["name"]
        channels = int(device.get("max_output_channels") or 0)
        score = score_output_device(device.get("name", ""), host, channels)
        if score < 0:
            continue
        rate = int(device.get("default_samplerate") or 48000)
        rows.append((score, index, device.get("name", ""), host, channels, rate))
    rows.sort(key=lambda row: row[0], reverse=True)
    return rows


def score_output_device(name, host, max_output_channels):
    """Prefer the XM4 stereo headphones. Skip TV / Broadcast virtual sinks."""
    if max_output_channels < 1:
        return -1
    name_l = (name or "").lower()
    host_l = (host or "").lower()
    skip = (
        "nvidia broadcast",
        "lg tv",
        "digital output",
        "spdif",
        "rtx-audio",
        "loopback",
        "oneplus",
        "aroma",
    )
    if any(part in name_l for part in skip):
        return -1
    score = 0
    if "wasapi" in host_l:
        score += 30
    if "wdm-ks" in host_l or "wdmks" in host_l:
        score += 20
    if "wh-1000" in name_l or "xm4" in name_l:
        score += 100
    if "headphones" in name_l:
        score += 40
    if "hands-free" in name_l or "headset" in name_l:
        score += 10
    return score


def _preferred_open_order(rows):
    """WDM-KS first: MME/WASAPI/DirectSound are exclusive-locked on this PC."""
    wdm = [row for row in rows if "wdm-ks" in row[3].lower()]
    other = [row for row in rows if row not in wdm]
    return wdm + other


def best_output_device():
    rows = list_scored_output_devices()
    return rows[0] if rows else None


def best_input_device():
    rows = _preferred_open_order(list_scored_input_devices())
    return rows[0] if rows else None


class SoundDeviceMicrophone(sr.AudioSource):
    """AudioSource that SpeechRecognition can listen() on."""

    def __init__(self, chunk_size=1024):
        # AudioSource.__init__ is abstract; do not call it.
        self.CHUNK = chunk_size
        self.SAMPLE_WIDTH = 2
        self.SAMPLE_RATE = 16000
        self.stream = None
        self.device_name = ""
        self.device_index = None
        self.kind = "MIC"
        self._channels = 1
        self._input = None

    def __enter__(self):
        last_error = None
        for _score, index, name, _host, channels, rate in _preferred_open_order(
            list_scored_input_devices()
        ):
            use_channels = 1 if channels <= 1 else 2
            try:
                wrapper = _CallbackInputStream(
                    device=index,
                    samplerate=rate,
                    channels=use_channels,
                    chunk=self.CHUNK,
                )
            except Exception as exc:
                last_error = exc
                continue
            self.device_index = index
            self.device_name = name
            self.SAMPLE_RATE = rate
            self._channels = use_channels
            self._input = wrapper
            self.stream = wrapper
            return self
        raise RuntimeError(
            "No working microphone (tried WDM-KS headset/Realtek). Last error: {}".format(
                last_error
            )
        )

    def __exit__(self, exc_type, exc_value, traceback):
        stream = self.stream
        self.stream = None
        if stream is not None:
            try:
                stream.close()
            except Exception:
                pass
        self._input = None


class _CallbackInputStream:
    """Queue-backed capture. WDM-KS rejects blocking PortAudio streams."""

    def __init__(self, device, samplerate, channels, chunk):
        self._channels = channels
        self._queue = queue.Queue(maxsize=32)
        self._leftover = b""
        self._closed = False

        def callback(indata, frames, time_info, status):
            del frames, time_info, status
            if self._closed:
                return
            payload = indata.tobytes() if hasattr(indata, "tobytes") else bytes(indata)
            try:
                self._queue.put_nowait(payload)
            except queue.Full:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    pass
                try:
                    self._queue.put_nowait(payload)
                except queue.Full:
                    pass

        stream = sd.InputStream(
            samplerate=samplerate,
            blocksize=chunk,
            device=device,
            dtype="int16",
            channels=channels,
            callback=callback,
        )
        stream.start()
        self._stream = stream

    def read(self, size):
        need = size * 2 * self._channels
        deadline = time.time() + 2.0
        while len(self._leftover) < need and not self._closed:
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            try:
                self._leftover += self._queue.get(timeout=remaining)
            except queue.Empty:
                break
        if len(self._leftover) < need:
            self._leftover += b"\x00" * (need - len(self._leftover))
        data, self._leftover = self._leftover[:need], self._leftover[need:]
        if self._channels == 2:
            data = audioop.tomono(data, 2, 0.5, 0.5)
        return data

    def is_stopped(self):
        try:
            return self._closed or not bool(self._stream.active)
        except Exception:
            return True

    def stop_stream(self):
        try:
            self._stream.stop()
        except Exception:
            pass

    def close(self):
        self._closed = True
        try:
            self.stop_stream()
        finally:
            try:
                self._stream.close()
            except Exception:
                pass
