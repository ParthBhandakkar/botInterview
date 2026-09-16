"""
transcriber.py — Real-time Speech-to-Text via Deepgram Streaming

Uses Deepgram's Nova-3 model over WebSocket for sub-300ms latency transcription.
Handles both interim (partial) and final results with smart pause detection.
There is no Google or Groq Whisper fallback.
"""

import os
import json
import queue
import time
import threading
import asyncio
from urllib.parse import quote

import websockets
from dotenv import load_dotenv

load_dotenv()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "")
DEEPGRAM_WS_URL = "wss://api.deepgram.com/v1/listen"
# Gate merges sentence finals into a paragraph. Keep STT cuts short (~1.5s).
UTTERANCE_END_MS = 1500
DEFAULT_PAUSE_S = 1.5


class DeepgramTranscriber:
    """
    Real-time streaming transcription using Deepgram WebSocket API.
    
    Sends raw PCM audio and receives transcripts with <300ms latency.
    Accumulates text and fires callback on pause detection.
    """

    def __init__(self, on_transcript=None, on_final_text=None, on_status=None,
                 pause_threshold=DEFAULT_PAUSE_S, source_label="", language="en",
                 keyterms=None):
        self.on_transcript = on_transcript
        self.on_final_text = on_final_text
        self.on_status = on_status or print
        self.pause_threshold = pause_threshold
        self.source_label = source_label
        self.language = language or "en"
        self.keyterms = list(keyterms or [])

        self._ws = None
        self._running = False
        self._loop = None
        self._thread = None
        self._pcm_queue = queue.Queue(maxsize=64)

        self.accumulated_text = ""
        self.last_speech_time = time.time()

        # Session counter prevents old threads from interfering after restart
        self._session_id = 0

    def _get_ws_url(self):
        """Build Deepgram WebSocket URL with parameters."""
        params = [
            "model=nova-3",
            "language={}".format(self.language or "en"),
            "smart_format=true",
            "punctuate=true",
            "interim_results=true",
            "utterance_end_ms={}".format(UTTERANCE_END_MS),
            "vad_events=true",
            "encoding=linear16",
            "sample_rate=16000",
            "channels=1",
        ]
        for term in self.keyterms:
            cleaned = (term or "").strip()
            if cleaned:
                params.append("keyterm={}".format(quote(cleaned, safe="")))
        return f"{DEEPGRAM_WS_URL}?{'&'.join(params)}"

    async def _connect_and_stream(self):
        """Main async loop: connect to Deepgram and stream audio."""
        url = self._get_ws_url()
        headers = {"Authorization": f"Token {DEEPGRAM_API_KEY}"}

        try:
            ws_version = int(websockets.__version__.split('.')[0])
            if ws_version >= 13:
                ws_kwargs = {"additional_headers": headers}
            else:
                ws_kwargs = {"extra_headers": headers}

            async with websockets.connect(url, ping_interval=20,
                                           ping_timeout=10,
                                           open_timeout=5,
                                           **ws_kwargs) as ws:
                self._ws = ws
                self.on_status(f"[{self.source_label}] Deepgram connected")

                await asyncio.gather(
                    self._send_audio(ws),
                    self._receive_transcripts(ws),
                )
        except websockets.exceptions.ConnectionClosed as e:
            if self._running:
                self.on_status(f"[{self.source_label}] Deepgram disconnected: {e}")
        except Exception as e:
            if self._running:
                self.on_status(f"[{self.source_label}] Deepgram error: {e}")
        finally:
            self._ws = None

    async def _send_audio(self, ws):
        """Send PCM from a thread-safe queue. asyncio.Queue cannot be created off-loop."""
        last_keep = time.monotonic()
        while self._running:
            try:
                data = self._pcm_queue.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.02)
                if time.monotonic() - last_keep < 0.5:
                    continue
                try:
                    await ws.send(json.dumps({"type": "KeepAlive"}))
                    last_keep = time.monotonic()
                except Exception:
                    break
                continue
            try:
                await ws.send(data)
            except Exception:
                break

    async def _receive_transcripts(self, ws):
        """Receive and process transcription results from Deepgram."""
        while self._running:
            try:
                result = await ws.recv()
                data = json.loads(result)

                msg_type = data.get("type", "")

                if msg_type == "Results":
                    channel = data.get("channel", {})
                    alternatives = channel.get("alternatives", [{}])
                    transcript = alternatives[0].get("transcript", "").strip()
                    is_final = data.get("is_final", False)

                    if transcript:
                        if self.on_transcript:
                            self.on_transcript(transcript, is_final)

                        if is_final:
                            self.accumulated_text += " " + transcript
                            self.last_speech_time = time.time()

                        # speech_final fires on 1-2s breaths. Keep accumulating until
                        # UtteranceEnd / pause_threshold so a paragraph stays one final.

                elif msg_type == "UtteranceEnd":
                    if self.accumulated_text.strip():
                        self._trigger_final()

            except websockets.exceptions.ConnectionClosed:
                break
            except Exception as e:
                if self._running:
                    self.on_status(f"[{self.source_label}] Recv error: {e}")
                break

    def _trigger_final(self):
        """Trigger the final text callback and reset accumulator."""
        text = self.accumulated_text.strip()
        if text and len(text) >= 5:
            if self.on_final_text:
                self.on_final_text(text)
        self.accumulated_text = ""

    def _run_pause_checker(self, session):
        """Background thread to check for pauses and trigger LLM."""
        while self._running and self._session_id == session:
            time.sleep(0.3)
            if (self.accumulated_text.strip() and
                    time.time() - self.last_speech_time > self.pause_threshold):
                self._trigger_final()

    def send_audio(self, audio_bytes):
        """Thread-safe method to queue 16 kHz PCM for Deepgram."""
        if not self._running or not audio_bytes:
            return
        try:
            self._pcm_queue.put_nowait(audio_bytes)
        except queue.Full:
            try:
                self._pcm_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._pcm_queue.put_nowait(audio_bytes)
            except queue.Full:
                pass

    def _run_event_loop(self, session):
        """Run the async event loop in a background thread."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop

        while self._running and self._session_id == session:
            try:
                loop.run_until_complete(self._connect_and_stream())
            except Exception as e:
                if self._running and self._session_id == session:
                    self.on_status(f"[{self.source_label}] Reconnecting: {e}")

            if self._running and self._session_id == session:
                time.sleep(2)

        try:
            if not loop.is_closed():
                loop.close()
        except Exception:
            pass
        if self._session_id == session:
            self._loop = None

    def start(self):
        """Start the transcriber."""
        if self._running:
            return

        old_thread = self._thread
        if old_thread and old_thread.is_alive():
            old_thread.join(timeout=2)

        self._session_id += 1
        session = self._session_id

        self._running = True
        self._ws = None
        while True:
            try:
                self._pcm_queue.get_nowait()
            except queue.Empty:
                break
        self.accumulated_text = ""
        self.last_speech_time = time.time()

        self._thread = threading.Thread(
            target=self._run_event_loop, args=(session,),
            daemon=True, name=f"DG-{self.source_label}",
        )
        self._thread.start()

        threading.Thread(
            target=self._run_pause_checker, args=(session,),
            daemon=True, name=f"Pause-{self.source_label}",
        ).start()

        self.on_status(f"[{self.source_label}] Transcriber started")

    def stop(self):
        """Stop the transcriber."""
        if not self._running:
            return

        self._running = False

        ws = self._ws
        loop = self._loop
        if ws and loop and not loop.is_closed():
            try:
                asyncio.run_coroutine_threadsafe(ws.close(), loop)
            except Exception:
                pass

        self._ws = None
        self.on_status(f"[{self.source_label}] Transcriber stopped")

    def clear(self):
        """Clear accumulated text."""
        self.accumulated_text = ""
