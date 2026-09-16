"""
stt_engine.py — Question capture is Deepgram Nova-3 only.

No Google and no Groq Whisper fallback. Overlay listen is the streaming SOTA path.
"""

import audioop
import time

from transcriber import DEFAULT_PAUSE_S, DEEPGRAM_API_KEY, DeepgramTranscriber

TARGET_STT_RATE = 16000
# Overlay copilot listens from launch. F7 only pauses; you do not arm each question.
OVERLAY_LISTEN_ON_LAUNCH = True


def capture_backend_name():
    return "Deepgram Nova-3"


def pcm_is_quiet(pcm, floor=280):
    if not pcm or len(pcm) < 640:
        return True
    return audioop.rms(pcm, 2) < floor


def should_warn_silence(now, last_loud, last_warn, quiet_after=8.0, every=15.0):
    """True when capture has been quiet long enough to tell the user."""
    if (now - last_loud) < quiet_after:
        return False
    if last_warn <= 0:
        return True
    return (now - last_warn) >= every


def resample_to_16k(pcm, src_rate, state=None, dest_rate=TARGET_STT_RATE):
    """Convert mono int16 PCM to 16 kHz. Returns (pcm, ratecv_state)."""
    if not pcm:
        return b"", state
    src_rate = int(src_rate or dest_rate)
    if src_rate == dest_rate:
        return pcm, state
    converted, state = audioop.ratecv(pcm, 2, 1, src_rate, dest_rate, state)
    return converted, state


def listen_questions(
    source,
    recognizer,
    *,
    is_running,
    is_listening,
    should_release,
    should_ignore,
    on_final,
    on_status,
    on_partial=None,
    on_level=None,
    language="en",
    keyterms=None,
):
    """Stream one open microphone into Deepgram until TTS needs the headset."""
    del recognizer
    if not DEEPGRAM_API_KEY:
        on_status("[SYSTEM] Deepgram Nova-3 is required. Set DEEPGRAM_API_KEY in .env.")
        time.sleep(2)
        return
    listen_deepgram(
        source,
        is_running=is_running,
        is_listening=is_listening,
        should_release=should_release,
        should_ignore=should_ignore,
        on_final=on_final,
        on_status=on_status,
        on_partial=on_partial,
        on_level=on_level,
        language=language,
        keyterms=keyterms,
    )


def listen_deepgram(
    source,
    *,
    is_running,
    is_listening,
    should_release,
    should_ignore,
    on_final,
    on_status,
    on_partial=None,
    on_level=None,
    language="en",
    keyterms=None,
):
    label = (getattr(source, "kind", None) or "MIC").upper()
    transcriber = DeepgramTranscriber(
        on_transcript=on_partial,
        on_final_text=on_final,
        on_status=on_status,
        pause_threshold=DEFAULT_PAUSE_S,
        source_label=label,
        language=language,
        keyterms=keyterms,
    )
    transcriber.start()
    rate_state = None
    last_loud = time.time()
    last_warn = 0.0
    try:
        while is_running():
            if not is_listening():
                if should_release():
                    break
                time.sleep(0.15)
                transcriber.clear()
                continue
            if should_release():
                break
            if should_ignore():
                time.sleep(0.08)
                continue
            raw = source.stream.read(source.CHUNK)
            pcm16, rate_state = resample_to_16k(raw, source.SAMPLE_RATE, rate_state)
            if pcm16:
                if on_level is not None:
                    if pcm_is_quiet(pcm16):
                        on_level(0.0)
                    else:
                        on_level(min(1.0, audioop.rms(pcm16, 2) / 8000.0))
                if pcm_is_quiet(pcm16):
                    now = time.time()
                    if should_warn_silence(now, last_loud, last_warn):
                        on_status(
                            "[SYSTEM] Silence on {}. Interviewer audio must play on these speakers/headphones.".format(
                                getattr(source, "device_name", None) or label
                            )
                        )
                        last_warn = now
                else:
                    last_loud = time.time()
                transcriber.send_audio(pcm16)
    finally:
        transcriber.stop()
