"""copilot_listener.py — Process-loopback listen loop for the overlay."""

import audioop
import time

import speech_recognition as sr

from loopback_source import QuestionCapture
from mic_source import SoundDeviceMicrophone
from stt_engine import capture_backend_name, listen_questions, pcm_is_quiet


def capture_loop(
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
    keyterms_fn=None,
):
    """Open interviewer capture and stream until the overlay stops."""
    recognizer = sr.Recognizer()
    while is_running():
        try:
            if should_release():
                time.sleep(0.15)
                continue
            with QuestionCapture() as source:
                if not is_running():
                    return
                if source.stream is None:
                    raise RuntimeError("Audio capture stream failed to open")
                kind = (getattr(source, "kind", None) or "MIC").upper()
                for warn in getattr(source, "capture_warnings", None) or ():
                    on_status("[SYSTEM] Capture fallback: {}".format(warn))
                if kind == "PROCESS":
                    on_status("[SYSTEM] Process: {}".format(source.device_name or "default"))
                    on_status(
                        "[SYSTEM] Hearing interviewer from meeting apps (Brave/Zoom/Teams), not the headphone mix."
                    )
                elif kind == "LOOPBACK":
                    on_status("[SYSTEM] Loopback: {}".format(source.device_name or "default"))
                    on_status("[SYSTEM] Hearing interviewer from headphone/speaker playback.")
                else:
                    err = getattr(source, "loopback_error", "") or "unknown"
                    on_status(
                        "[SYSTEM] Loopback failed ({}). Using mouth mic; interviewer in headphones will not be heard.".format(
                            err
                        )
                    )
                on_status(
                    "[SYSTEM] Question capture: {}. Auto Answer waits until the interviewer finishes the paragraph.".format(
                        capture_backend_name()
                    )
                )
                terms = keyterms_fn() if keyterms_fn else None
                lang = language() if callable(language) else language
                listen_questions(
                    source,
                    recognizer,
                    is_running=is_running,
                    is_listening=is_listening,
                    should_release=should_release,
                    should_ignore=should_ignore,
                    on_final=on_final,
                    on_status=on_status,
                    on_partial=on_partial,
                    on_level=on_level,
                    language=lang,
                    keyterms=terms,
                )
        except Exception as outer_e:
            if not is_running():
                return
            on_status("[SYSTEM] Audio Reconnecting: {}".format(outer_e))
            time.sleep(2)


def self_capture_loop(
    *,
    is_running,
    is_listening,
    should_release,
    on_final,
    on_status,
    on_partial=None,
    language="en",
    should_ignore=None,
):
    """Optional mouth-mic transcript of the candidate. Never used for Auto Answer."""
    ignore_fn = should_ignore or (lambda: False)
    recognizer = sr.Recognizer()
    while is_running():
        if not is_listening():
            time.sleep(0.2)
            continue
        try:
            with SoundDeviceMicrophone() as source:
                if not is_running() or not is_listening():
                    return
                on_status("[SYSTEM] Hearing you from {} (your words are logged, not auto-answered).".format(
                    source.device_name or "mic"
                ))
                listen_questions(
                    source,
                    recognizer,
                    is_running=is_running,
                    is_listening=is_listening,
                    should_release=should_release,
                    should_ignore=ignore_fn,
                    on_final=on_final,
                    on_status=on_status,
                    on_partial=on_partial,
                    on_level=None,
                    language=language() if callable(language) else language,
                )
        except Exception as exc:
            if not is_running():
                return
            on_status("[SYSTEM] Your mic: {}".format(exc))
            time.sleep(2)


def level_from_pcm(pcm):
    """0..1 meter from int16 PCM, or 0 if quiet."""
    rms = audioop.rms(pcm, 2)
    return min(1.0, rms / 8000.0)
