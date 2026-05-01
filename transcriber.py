"""
transcriber.py — Real-time Speech-to-Text via Deepgram Streaming

Uses Deepgram's Nova-3 model over WebSocket for sub-300ms latency transcription.
Handles both interim (partial) and final results with smart pause detection.
Falls back to Google Speech API if Deepgram is unavailable.
"""

import os
import json
import time
import threading
import asyncio
import websockets
from dotenv import load_dotenv

load_dotenv()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "")
DEEPGRAM_WS_URL = "wss://api.deepgram.com/v1/listen"


class DeepgramTranscriber:
    """
    Real-time streaming transcription using Deepgram WebSocket API.
    
    Sends raw PCM audio and receives transcripts with <300ms latency.
    Accumulates text and fires callback on pause detection.
    """

    def __init__(self, on_transcript=None, on_final_text=None, on_status=None,
                 pause_threshold=2.0, source_label=""):
        self.on_transcript = on_transcript
        self.on_final_text = on_final_text
        self.on_status = on_status or print
        self.pause_threshold = pause_threshold
        self.source_label = source_label

        self._ws = None
        self._running = False
        self._loop = None
        self._thread = None
        self._send_queue = None

        self.accumulated_text = ""
        self.last_speech_time = time.time()

        # Session counter prevents old threads from interfering after restart
        self._session_id = 0

    def _get_ws_url(self):
        """Build Deepgram WebSocket URL with parameters."""
        params = [
            "model=nova-3",
            "language=en",
            "smart_format=true",
            "punctuate=true",
            "interim_results=true",
            "utterance_end_ms=1500",
            "vad_events=true",
            "encoding=linear16",
            "sample_rate=16000",
            "channels=1",
        ]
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
        """Send audio chunks from the queue to Deepgram."""
        while self._running:
            try:
                data = await asyncio.wait_for(self._send_queue.get(), timeout=0.5)
                await ws.send(data)
            except asyncio.TimeoutError:
                # Send keepalive
                try:
                    await ws.send(json.dumps({"type": "KeepAlive"}))
                except:
                    break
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
                    speech_final = data.get("speech_final", False)

                    if transcript:
                        if self.on_transcript:
                            self.on_transcript(transcript, is_final)

                        if is_final:
                            self.accumulated_text += " " + transcript
                            self.last_speech_time = time.time()

                        # If Deepgram detected end of utterance
                        if speech_final and self.accumulated_text.strip():
                            self._trigger_final()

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
        if text and len(text) > 5:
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
        """Thread-safe method to queue audio for sending to Deepgram."""
        if not self._running:
            return
        loop = self._loop
        sq = self._send_queue
        if loop and sq and not loop.is_closed():
            try:
                asyncio.run_coroutine_threadsafe(sq.put(audio_bytes), loop)
            except Exception:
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
        self._send_queue = asyncio.Queue()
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
        self._send_queue = None
        self.on_status(f"[{self.source_label}] Transcriber stopped")

    def clear(self):
        """Clear accumulated text."""
        self.accumulated_text = ""


class GoogleFallbackTranscriber:
    """
    Fallback transcriber using Google Speech Recognition.
    Used when Deepgram is unavailable.
    """

    def __init__(self, on_transcript=None, on_final_text=None, on_status=None,
                 pause_threshold=2.0):
        import speech_recognition as sr
        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()
        self.on_transcript = on_transcript
        self.on_final_text = on_final_text
        self.on_status = on_status or print
        self.pause_threshold = pause_threshold

        self._running = False
        self.accumulated_text = ""
        self.last_speech_time = time.time()

    def start(self):
        self._running = True
        thread = threading.Thread(target=self._listen_loop, daemon=True)
        thread.start()

    def _listen_loop(self):
        import speech_recognition as sr
        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=1)
            self.on_status("[FALLBACK] Google Speech ready")

            while self._running:
                try:
                    audio = self.recognizer.listen(source, timeout=1, phrase_time_limit=3)
                    text = self.recognizer.recognize_google(audio).strip()
                    if text:
                        self.accumulated_text += " " + text
                        self.last_speech_time = time.time()
                        if self.on_transcript:
                            self.on_transcript(text, True)

                        # Check for pause
                        if time.time() - self.last_speech_time > self.pause_threshold:
                            if self.on_final_text and len(self.accumulated_text.strip()) > 5:
                                self.on_final_text(self.accumulated_text.strip())
                            self.accumulated_text = ""

                except (sr.UnknownValueError, sr.WaitTimeoutError):
                    # Check pause on silence
                    if (self.accumulated_text.strip() and
                            time.time() - self.last_speech_time > self.pause_threshold):
                        if self.on_final_text and len(self.accumulated_text.strip()) > 5:
                            self.on_final_text(self.accumulated_text.strip())
                        self.accumulated_text = ""
                except Exception as e:
                    self.on_status(f"[FALLBACK] Error: {e}")
                    time.sleep(1)

    def stop(self):
        self._running = False

    def send_audio(self, audio_bytes):
        """No-op for fallback (uses its own mic capture)."""
        pass

    def clear(self):
        self.accumulated_text = ""
