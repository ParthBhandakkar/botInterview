"""
audio_capture.py — Dual Audio Capture (Mic + System Loopback via WASAPI)

Captures both microphone input and system audio (interviewer's voice from 
speakers/headphones) using pyaudiowpatch's WASAPI loopback mode.
No need for "Stereo Mix" — works directly with any output device.
"""

import threading
import queue
import time
import pyaudiowpatch as pyaudio

# Audio format constants matching Deepgram's expected input
FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 16000
CHUNK = 4096  # ~256ms chunks for low latency


class AudioCapture:
    """Manages dual audio streams: microphone + system loopback."""

    def __init__(self, on_mic_audio=None, on_system_audio=None, on_status=None):
        """
        Args:
            on_mic_audio: Callback(bytes) when mic audio chunk is ready
            on_system_audio: Callback(bytes) when system audio chunk is ready
            on_status: Callback(str) for status messages
        """
        self.on_mic_audio = on_mic_audio
        self.on_system_audio = on_system_audio
        self.on_status = on_status or print

        self._running = False
        self._mic_thread = None
        self._loopback_thread = None
        self._pa = None

    def _find_loopback_device(self, pa):
        """Find the WASAPI loopback device for the default speakers."""
        try:
            # Get default output device name
            wasapi_info = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_output_idx = wasapi_info["defaultOutputDevice"]
            default_speakers = pa.get_device_info_by_index(default_output_idx)
            speaker_name = default_speakers["name"]
            self.on_status(f"[AUDIO] Default speakers: {speaker_name}")

            if default_speakers.get("isLoopbackDevice"):
                return default_speakers

            # Method 1: Use the generator if available
            try:
                for loopback in pa.get_loopback_device_info_generator():
                    self.on_status(f"[AUDIO] Found loopback: {loopback['name']}")
                    if speaker_name in loopback["name"]:
                        self.on_status(f"[AUDIO] Matched loopback: {loopback['name']}")
                        return loopback
            except Exception as e:
                self.on_status(f"[AUDIO] Generator method failed: {e}")

            # Method 2: Scan ALL devices for loopback flag or [Loopback] name
            all_loopbacks = []
            for i in range(pa.get_device_count()):
                try:
                    dev = pa.get_device_info_by_index(i)
                    is_loopback = dev.get("isLoopbackDevice", False)
                    has_loopback_name = "[Loopback]" in dev.get("name", "")
                    if (is_loopback or has_loopback_name) and dev["maxInputChannels"] > 0:
                        all_loopbacks.append(dev)
                        self.on_status(f"[AUDIO] Loopback device [{i}]: {dev['name']}")
                except Exception:
                    continue

            # Match against default speaker name
            for lb in all_loopbacks:
                if speaker_name in lb["name"]:
                    self.on_status(f"[AUDIO] Matched loopback: {lb['name']} (index {lb['index']})")
                    return lb

            # If no match, use first available loopback
            if all_loopbacks:
                lb = all_loopbacks[0]
                self.on_status(f"[AUDIO] Using first loopback: {lb['name']} (index {lb['index']})")
                return lb

        except Exception as e:
            self.on_status(f"[AUDIO] Loopback search error: {e}")

        return None

    def _find_mic_device(self, pa):
        """Find the default WASAPI microphone device."""
        try:
            wasapi_info = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_input_idx = wasapi_info["defaultInputDevice"]
            mic_info = pa.get_device_info_by_index(default_input_idx)
            self.on_status(f"[AUDIO] Microphone: {mic_info['name']}")
            return mic_info
        except Exception as e:
            self.on_status(f"[AUDIO] Mic search error: {e}")
            return None

    def _run_mic_stream(self):
        """Continuously capture microphone audio."""
        time.sleep(0.5)  # Stagger startup to avoid PyAudio conflicts
        pa = pyaudio.PyAudio()
        try:
            mic_info = self._find_mic_device(pa)
            if not mic_info:
                self.on_status("[AUDIO] No microphone found!")
                return

            # Use the mic's native sample rate to prevent format errors
            mic_rate = int(mic_info.get("defaultSampleRate", RATE))
            mic_channels = max(1, int(mic_info.get("maxInputChannels", 1)))
            # Clamp to mono for simplicity
            mic_channels = min(mic_channels, 1)

            self.on_status(f"[AUDIO] Opening mic: {mic_rate}Hz, {mic_channels}ch")

            stream = pa.open(
                format=FORMAT,
                channels=mic_channels,
                rate=mic_rate,
                input=True,
                input_device_index=mic_info["index"],
                frames_per_buffer=CHUNK,
            )

            self.on_status("[AUDIO] Mic stream started")
            while self._running:
                try:
                    data = stream.read(CHUNK, exception_on_overflow=False)
                    # Resample to 16kHz mono if needed
                    if mic_rate != RATE or mic_channels != 1:
                        data = self._resample(data, mic_rate, mic_channels)
                    if self.on_mic_audio:
                        self.on_mic_audio(data)
                except OSError as e:
                    self.on_status(f"[AUDIO] Mic read error: {e}")
                    time.sleep(0.1)

            stream.stop_stream()
            stream.close()
        except Exception as e:
            import traceback
            self.on_status(f"[AUDIO] Mic stream error: {e}")
            traceback.print_exc()
        finally:
            pa.terminate()

    def _run_loopback_stream(self):
        """Continuously capture system audio via WASAPI loopback."""
        time.sleep(1.0)  # Stagger startup to avoid PyAudio conflicts
        pa = pyaudio.PyAudio()
        try:
            loopback_info = self._find_loopback_device(pa)
            if not loopback_info:
                self.on_status("[AUDIO] No loopback device found! Cannot hear interviewer.")
                return

            # Use native sample rate and channels from the loopback device
            native_rate = int(loopback_info["defaultSampleRate"])
            native_channels = max(1, int(loopback_info.get("maxInputChannels", 2)))

            self.on_status(f"[AUDIO] Opening loopback: {native_rate}Hz, {native_channels}ch, idx={loopback_info['index']}")

            try:
                stream = pa.open(
                    format=FORMAT,
                    channels=native_channels,
                    rate=native_rate,
                    input=True,
                    input_device_index=loopback_info["index"],
                    frames_per_buffer=CHUNK,
                )
            except Exception as e:
                self.on_status(f"[AUDIO] Loopback open failed ({e}), trying with 2ch/48000Hz")
                # Fallback: common format
                native_rate = 48000
                native_channels = 2
                stream = pa.open(
                    format=FORMAT,
                    channels=native_channels,
                    rate=native_rate,
                    input=True,
                    input_device_index=loopback_info["index"],
                    frames_per_buffer=CHUNK,
                )

            self.on_status(f"[AUDIO] Loopback stream started ({native_rate}Hz, {native_channels}ch)")

            while self._running:
                try:
                    data = stream.read(CHUNK, exception_on_overflow=False)

                    # Convert to mono 16kHz if needed for Deepgram
                    if native_channels > 1 or native_rate != RATE:
                        data = self._resample(data, native_rate, native_channels)

                    if self.on_system_audio:
                        self.on_system_audio(data)
                except OSError:
                    time.sleep(0.1)

            stream.stop_stream()
            stream.close()
        except Exception as e:
            self.on_status(f"[AUDIO] Loopback stream error: {e}")
        finally:
            pa.terminate()

    def _resample(self, data, source_rate, source_channels):
        """Resample multi-channel audio to mono 16kHz PCM16."""
        import struct
        import array

        # Unpack as int16 samples
        samples = array.array('h', data)

        # Mix to mono: average channels
        if source_channels > 1:
            mono = []
            for i in range(0, len(samples), source_channels):
                chunk_vals = samples[i:i + source_channels]
                if chunk_vals:
                    mono.append(sum(chunk_vals) // len(chunk_vals))
            samples = mono
        else:
            samples = list(samples)

        # Resample to 16kHz using simple decimation/interpolation
        if source_rate != RATE:
            ratio = source_rate / RATE
            new_length = int(len(samples) / ratio)
            resampled = []
            for i in range(new_length):
                idx = int(i * ratio)
                if idx < len(samples):
                    resampled.append(samples[idx])
            samples = resampled

        return struct.pack(f'<{len(samples)}h', *samples)

    def start(self):
        """Start both audio capture streams."""
        if self._running:
            return

        if self._mic_thread and self._mic_thread.is_alive():
            self._mic_thread.join(timeout=2)
        if self._loopback_thread and self._loopback_thread.is_alive():
            self._loopback_thread.join(timeout=2)

        self._running = True
        self.on_status("[AUDIO] Starting dual capture...")

        self._mic_thread = threading.Thread(
            target=self._run_mic_stream, daemon=True, name="MicCapture",
        )
        self._mic_thread.start()

        self._loopback_thread = threading.Thread(
            target=self._run_loopback_stream, daemon=True, name="LoopbackCapture",
        )
        self._loopback_thread.start()

    def stop(self):
        """Stop all audio capture."""
        if not self._running:
            return
        self._running = False
        self.on_status("[AUDIO] Stopping capture...")

    @property
    def is_running(self):
        return self._running
