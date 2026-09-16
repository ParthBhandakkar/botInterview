"""main_overlay.py — Stealth copilot overlay wiring."""

import argparse
import msvcrt
import os
import sys
import threading
import time
import tkinter as tk

import keyboard
import pyaudiowpatch as p_audio
from dotenv import load_dotenv

from answer_context import build_spoken_messages, read_label
from answer_format import CardHistory, card_plain_text, parse_answer_card
from avatar_interviewer import AvatarInterviewer
from copilot_listener import capture_loop, self_capture_loop
from debrief_engine import generate_debrief
from debrief_window import show_debrief_window
from identity import ensure_identity_dirs
from interview_coach import with_turn_coaching
from job_import_service import import_job_with_llm
from job_store import (
    append_session_summary,
    ensure_profile_for_session,
    freeze_session_snapshot,
    load_json,
)
from job_workspace_ui import show_workspace_window
from live_context import extra_keyterms, render_live_block, should_search_now
from llm_engine import LLMEngine, build_screen_system_prompt, build_system_prompt
from overlay_layout import NUDGE_PX
from overlay_ui import OverlayChrome
from practice_dialog import show_practice_dialog
from practice_engine import pick_practice_questions
from prep_engine import load_prep
from question_gate import QuestionGate
from research_cache import load_research
from screen_context import (
    ScreenGate,
    average_hash,
    capture_target,
    needs_screen_context,
    pick_target_hwnd,
    prepare_jpeg,
)
from session_config import (
    LENGTH_TOKENS,
    SESSIONS_DIR,
    ensure_session_dirs,
    load_last_session,
    save_last_session,
)
from session_dialog import show_session_dialog
from session_editor import show_edit_session
from session_events import (
    append_event,
    avatar_role_name,
    loopback_route,
    new_event,
    self_mic_route,
    write_status,
)
from session_notes import (
    append_card,
    append_transcript,
    fallback_notes,
    new_session_dir,
    notes_messages,
    overlay_log_path,
    read_transcript,
    transcript_path,
    write_notes_file,
)
from stealth_overlay import (
    WDA_EXCLUDEFROMCAPTURE,
    capture_affinity,
    harden_window,
    set_no_activate,
)
from stt_engine import OVERLAY_LISTEN_ON_LAUNCH
from stt_keyterms import keyterms_for_session

sys.modules.setdefault("pyaudio", p_audio)

load_dotenv()
ensure_identity_dirs()

_STDIO_HIDDEN = sys.stdout is None


def _redirect_stdio(path):
    """pythonw has no console; keep prints on a session log file."""
    if not _STDIO_HIDDEN:
        return None
    handle = open(path, "a", encoding="utf-8")
    old = sys.stdout
    sys.stdout = handle
    sys.stderr = handle
    try:
        if old is not None and old is not sys.__stdout__ and getattr(old, "closed", False) is False:
            if getattr(old, "name", "") != path:
                old.close()
    except Exception:
        pass
    return handle


def acquire_overlay_lock():
    lock_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".overlay.lock")
    handle = open(lock_path, "a+", encoding="utf-8")
    try:
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        handle.close()
        print("botInterview is already running. Press F10 in that overlay to quit.")
        sys.exit(1)
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


class AssistantOverlay(tk.Tk):
    def __init__(self, session, start_mock=False, start_give=False):
        super().__init__()
        self.session = session
        self.title("Notes")
        self.attributes("-topmost", True)
        self.overrideredirect(True)
        self.is_listening = OVERLAY_LISTEN_ON_LAUNCH
        self.auto_answer = bool(session.auto_answer)
        self._running = True
        self._started = time.time()
        self._last_partial_log = 0.0
        self._capture_kind = "PROCESS"
        self._restart_listen = False
        self._answer_gen = 0
        self._quit_armed_at = 0.0
        self._panicked = False
        self._log_handle = None
        self.gate = QuestionGate()
        self.history = CardHistory()
        self.profile = ensure_profile_for_session(session)
        self.notes_dir = new_session_dir(
            session.company or session.title or "session",
            profile_id=self.profile.profile_id,
        )
        freeze_session_snapshot(self.notes_dir, self.profile)
        self.research = load_research(self.profile.profile_id)
        self.prep = load_prep(self.profile.profile_id)
        session.research_block = render_live_block(self.profile, self.research, self.prep)
        session.research_terms = extra_keyterms(self.research, self.prep, self.profile)
        self.screen_gate = ScreenGate()
        self._last_hwnd = 0
        self._last_self = ""
        self._practice = dict(getattr(session, "practice_defaults", None) or {})
        if start_mock:
            session.transcribe_self = True
        append_event(
            self.notes_dir,
            new_event(
                "session_start",
                profile_id=self.profile.profile_id,
                snapshot_id=self.profile.profile_id,
                mode=session.mode,
                session_type="practice" if start_mock else "live",
            ),
        )
        write_status(
            self.notes_dir,
            profile_id=self.profile.profile_id,
            snapshot_id=self.profile.profile_id,
            session_type="practice" if start_mock else "live",
            debrief_status="not_started",
        )
        self._open_overlay_log()
        self._keyterms = keyterms_for_session(session, extra_terms=session.research_terms)
        self.system_prompt = build_system_prompt(session, research_block=session.research_block)
        self.screen_prompt = build_screen_system_prompt(session)

        self.ui = OverlayChrome(self, {
            "on_answer": self.manual_answer,
            "on_screenshot": self.trigger_solve_screen,
            "on_chat": self.toggle_chat,
            "on_chat_send": self.send_chat,
            "on_auto": self.toggle_auto,
            "on_listen": self.toggle_listen,
            "on_self_listen": self.toggle_self_listen,
            "on_collapse": self.toggle_collapse,
            "on_prev": self.show_prev,
            "on_next": self.show_next,
            "on_clear": self.clear_answer,
            "on_copy": self.copy_card,
            "on_copy_code": self.copy_code,
            "on_regen": lambda: self.rerun_answer(hotter=True),
            "on_shorter": lambda: self.rerun_answer(length="short"),
            "on_longer": lambda: self.rerun_answer(length="long"),
            "on_edit": self.edit_session,
            "on_workspace": self.open_workspace,
            "on_debrief": self.open_debrief,
            "on_auto_screen": self.toggle_auto_screen,
            "on_open_notes": self.open_notes,
            "on_end": self.end_session,
            "on_quit": self._end_and_quit,
            "on_drag_start": self.start_move,
            "on_drag": self.do_move,
            "on_resize_start": self._start_resize,
            "on_resize": self._do_resize,
        })
        self.ui.set_auto(self.auto_answer)
        self.ui.set_capture(self._capture_kind, self.is_listening)
        self.self_listening = bool(getattr(session, "transcribe_self", False))
        self.ui.set_self_listen(self.self_listening)
        self.add_text("[SYSTEM] Saving live to {}".format(transcript_path(self.notes_dir)))
        self.avatar_interviewer = AvatarInterviewer(parent=self, on_log=self.add_text)
        self.avatar_interviewer.bind_job(
            session,
            research_block=session.research_block,
            scenario=self._practice.get("scenario") or "",
            questions=pick_practice_questions(self.prep, self._practice.get("scenario") or "general"),
        )
        self.llm = self.avatar_interviewer.llm
        self.llm.set_session(session)
        self.ui.set_auto_screen(bool(session.auto_screen_context))
        self.after(400, self.setup_stealth_mechanisms)
        self.after(400, self._tick_timer)
        self.after(400, self._poll_gate)
        self.after(5000, self._recheck_stealth)
        self.listen_thread = threading.Thread(target=self._listen, daemon=True)
        self.listen_thread.start()
        self.self_thread = threading.Thread(target=self._listen_self, daemon=True)
        self.self_thread.start()
        self.setup_hotkeys()
        if start_mock:
            self.after(800, self._start_practice)
        if start_give:
            self.after(800, self.boot_avatar_candidate)

    def add_text(self, text, tag=None, end="\n"):
        self.ui.add_text(text, tag=tag, end=end)
        self._write_overlay_log(text)

    def _open_overlay_log(self):
        path = overlay_log_path(self.notes_dir)
        try:
            handle = _redirect_stdio(path)
            if handle is None:
                handle = open(path, "a", encoding="utf-8")
            self._log_handle = handle
        except Exception:
            self._log_handle = None

    def _write_overlay_log(self, text):
        handle = self._log_handle
        if handle is None:
            return
        try:
            handle.write(str(text) + "\n")
            handle.flush()
        except Exception:
            pass

    def start_move(self, event):
        self.x = event.x
        self.y = event.y

    def do_move(self, event):
        self.geometry("+{}+{}".format(self.winfo_x() + (event.x - self.x), self.winfo_y() + (event.y - self.y)))

    def _start_resize(self, event):
        self._resize_start_x = event.x_root
        self._resize_start_y = event.y_root
        self._resize_start_w = self.winfo_width()
        self._resize_start_h = self.winfo_height()

    def _do_resize(self, event):
        min_w, min_h = self.ui.min_size()
        new_w = max(min_w, self._resize_start_w + (event.x_root - self._resize_start_x))
        new_h = max(min_h, self._resize_start_h + (event.y_root - self._resize_start_y))
        self.geometry("{}x{}".format(new_w, new_h))
        self.ui.remember_size(new_w, new_h)

    def setup_hotkeys(self):
        keys = self.session.hotkeys
        mapping = (
            (keys.get("answer", "f2"), self.manual_answer),
            (keys.get("chat", "f3"), self.toggle_chat),
            (keys.get("collapse", "f4"), self.toggle_collapse),
            (keys.get("auto", "f6"), self.toggle_auto),
            (keys.get("listen", "f7"), self.toggle_listen),
            (keys.get("screenshot", "f8"), self.trigger_solve_screen),
            (keys.get("avatar", "f9"), self.toggle_avatar_interview),
            (keys.get("quit", "f10"), self.quit_app),
            (keys.get("prev", "ctrl+alt+left"), self.show_prev),
            (keys.get("next", "ctrl+alt+right"), self.show_next),
            (keys.get("clear", "ctrl+alt+backspace"), self.clear_answer),
            (keys.get("move_left", "ctrl+shift+left"), lambda: self.ui.nudge(-NUDGE_PX, 0)),
            (keys.get("move_right", "ctrl+shift+right"), lambda: self.ui.nudge(NUDGE_PX, 0)),
            (keys.get("move_up", "ctrl+shift+up"), lambda: self.ui.nudge(0, -NUDGE_PX)),
            (keys.get("move_down", "ctrl+shift+down"), lambda: self.ui.nudge(0, NUDGE_PX)),
            (keys.get("self_listen", "ctrl+alt+m"), self.toggle_self_listen),
            (keys.get("panic", "ctrl+shift+h"), self.toggle_panic),
        )
        try:
            for key, fn in mapping:
                keyboard.add_hotkey(key, fn, suppress=True)
            self.add_text(
                "[HOTKEYS] F2 Answer | F3 Chat | F4 Collapse | F6 Auto | F7 Listen | F8 Shot | "
                "Ctrl+Alt+M your mic | Ctrl+Shift+H hide | F10 twice to quit"
            )
        except Exception as exc:
            self.add_text("[SYSTEM] Failed to register hotkeys: {}".format(exc))

    def toggle_listen(self):
        self.is_listening = not self.is_listening
        self.ui.set_capture(self._capture_kind, self.is_listening)
        self.add_text("[SYSTEM] RECORDING {}".format("ON" if self.is_listening else "OFF"))

    def toggle_self_listen(self):
        self.self_listening = not self.self_listening
        self.session.transcribe_self = self.self_listening
        self.ui.set_self_listen(self.self_listening)
        self.add_text("[SYSTEM] Your mic {}".format("ON" if self.self_listening else "OFF"))

    def toggle_auto(self):
        self.auto_answer = not self.auto_answer
        self.ui.set_auto(self.auto_answer)
        self.add_text("[SYSTEM] Auto Answer {}".format("ON" if self.auto_answer else "OFF"))

    def toggle_chat(self):
        self.ui.toggle_chat()
        try:
            set_no_activate(self.winfo_id(), not self.ui.chat_open())
        except Exception:
            pass
        if self.ui.chat_open():
            try:
                self.ui.chat_entry.focus_force()
            except Exception:
                pass

    def _overlay_windows(self):
        windows = [self]
        try:
            for child in self.winfo_children():
                if isinstance(child, tk.Toplevel):
                    windows.append(child)
        except Exception:
            pass
        return windows

    def toggle_panic(self):
        self._panicked = not self._panicked
        for win in self._overlay_windows():
            try:
                if self._panicked:
                    win.withdraw()
                else:
                    win.deiconify()
                    win.attributes("-topmost", True)
            except Exception:
                pass
        if self._panicked:
            self.add_text("[SYSTEM] Hidden. Ctrl+Shift+H to show.")
        else:
            self.add_text("[SYSTEM] Overlay shown.")

    def toggle_collapse(self):
        self.ui.toggle_collapsed()

    def toggle_avatar_interview(self):
        self.avatar_interviewer.toggle(enable_listening=self._ensure_listening)

    def _ensure_listening(self):
        if not self.is_listening:
            self.toggle_listen()

    def boot_avatar_candidate(self):
        self.avatar_interviewer.start_give(self._ensure_listening)

    def setup_stealth_mechanisms(self):
        try:
            self.update_idletasks()
            ok, _hwnd, detail = harden_window(self.winfo_id(), no_activate=True)
            if ok:
                self.add_text("[STEALTH] Overlay hidden from Zoom/Teams capture.")
            else:
                self.add_text("[STEALTH] Partial: {}.".format(detail))
        except Exception as exc:
            self.add_text("[ERROR]: Failed stealth overlay: {}".format(exc))

    def _recheck_stealth(self):
        if not self._running:
            return
        try:
            _hwnd, value = capture_affinity(self.winfo_id())
            if value != WDA_EXCLUDEFROMCAPTURE:
                harden_window(self.winfo_id(), no_activate=not self.ui.chat_open())
                self.add_text("[STEALTH] Re-applied capture hide.")
        except Exception:
            pass
        self.after(5000, self._recheck_stealth)

    def _tick_timer(self):
        if not self._running:
            return
        self.ui.set_timer(time.time() - self._started)
        self.after(1000, self._tick_timer)

    def _poll_gate(self):
        if not self._running:
            return
        if self.auto_answer and not self.avatar_interviewer.owns_transcripts():
            fired = self.gate.flush()
            if fired:
                self._start_answer(fired, "spoken")
        self.ui.set_hold_state(self.gate.hold_status())
        self.after(400, self._poll_gate)

    def _should_release_capture(self):
        if self._restart_listen:
            self._restart_listen = False
            return True
        return bool(self.avatar_interviewer.should_release_mic())

    def _listen(self):
        capture_loop(
            is_running=lambda: self._running,
            is_listening=lambda: self.is_listening,
            should_release=self._should_release_capture,
            should_ignore=self.avatar_interviewer.should_ignore_mic,
            on_final=self._on_captured_question,
            on_status=lambda msg: self.add_text(msg, tag="system"),
            on_partial=self._on_partial_transcript,
            on_level=lambda rms: self.after(0, lambda r=rms: self.ui.set_level(r)),
            language=lambda: self.session.language or "en",
            keyterms_fn=lambda: self._keyterms,
        )

    def _listen_self(self):
        self_capture_loop(
            is_running=lambda: self._running,
            is_listening=lambda: self.self_listening,
            should_release=self.avatar_interviewer.should_release_mic,
            on_final=self._on_self_transcript,
            on_status=lambda msg: self.add_text(msg, tag="system"),
            on_partial=None,
            language=lambda: self.session.language or "en",
            should_ignore=self.avatar_interviewer.should_ignore_mic,
        )

    def _on_partial_transcript(self, text, is_final=False):
        cleaned = (text or "").strip()
        if not cleaned or not self.is_listening:
            return
        self.gate.note_speech()
        if is_final:
            return
        now = time.time()
        if now - self._last_partial_log < 0.8:
            return
        self._last_partial_log = now
        self.add_text("[Hearing]: {}".format(cleaned), tag="user")

    def _on_captured_question(self, text):
        cleaned = (text or "").strip()
        if not self.is_listening or len(cleaned) < 5:
            return
        if self.avatar_interviewer.should_ignore_mic():
            return
        route = loopback_route(avatar_role_name(self.avatar_interviewer))
        if route["speaker"]:
            self.add_text("[Transcript]: {}".format(cleaned), tag="user")
            self._note(route["speaker"], cleaned)
        if route["feed_avatar"]:
            self.add_text("[SYSTEM] Utterance -> Avatar turn")
            self.avatar_interviewer.on_candidate_utterance(cleaned)
            return
        if not route["use_gate"]:
            return
        fired = self.gate.on_final(cleaned)
        if fired:
            append_event(
                self.notes_dir,
                new_event("question_fire", elapsed_s=time.time() - self._started, text=fired),
            )
            if self.session.auto_screen_context and needs_screen_context(fired):
                self.trigger_solve_screen(fired)
            elif self.auto_answer:
                self._start_answer(fired, "spoken", updating=True)

    def manual_answer(self):
        text = self.gate.recent_window()
        if len(text) < 5:
            self.add_text("[SYSTEM] No recent transcript to answer.")
            return
        self._start_answer(text, "spoken")

    def send_chat(self):
        message = self.ui.pop_chat()
        if not message:
            return
        self._note("You", message)
        self._start_answer(message, "chat")

    def _on_self_transcript(self, text):
        cleaned = (text or "").strip()
        if not self.self_listening or len(cleaned) < 5:
            return
        self._last_self = cleaned
        self.avatar_interviewer._last_candidate = cleaned
        route = self_mic_route(avatar_role_name(self.avatar_interviewer))
        label = "[CANDIDATE]: " if route["speaker"] == "Candidate" else "[YOU]: "
        self.add_text(label + cleaned, tag="user")
        self._note(route["speaker"], cleaned)
        if route["feed_avatar"]:
            self.avatar_interviewer.on_candidate_utterance(cleaned)

    def _note(self, speaker, text):
        elapsed = time.time() - self._started
        if getattr(self.session, "save_transcript", True):
            append_transcript(self.notes_dir, speaker, text, elapsed_s=elapsed)
        append_event(
            self.notes_dir,
            new_event(
                "speech",
                elapsed_s=elapsed,
                speaker=speaker,
                text=text,
                profile_id=getattr(self.session, "profile_id", ""),
            ),
        )

    def _token_sink(self):
        buf = []
        last = [0.0]

        def on_token(chunk):
            buf.append(chunk or "")
            now = time.time()
            if now - last[0] < 0.15:
                return
            last[0] = now
            draft = "".join(buf)
            self.after(0, lambda d=draft: self.ui.show_draft(d))

        return on_token

    def _start_answer(self, question, source, length=None, hotter=False, updating=False):
        self._answer_gen += 1
        gen = self._answer_gen
        try:
            self.llm.cancel()
        except Exception:
            pass
        self.gate.mark_answered(question)
        if updating:
            self.add_text("[SYSTEM] Updating...")
        threading.Thread(
            target=self._answer_task,
            args=(question, source, gen, length, hotter),
            daemon=True,
        ).start()

    def rerun_answer(self, length=None, hotter=False):
        card = self.history.current()
        question = (getattr(card, "question", "") if card else "") or self.gate.recent_window()
        if len(question or "") < 5:
            self.add_text("[SYSTEM] No question to regenerate.")
            return
        self._start_answer(question, "spoken", length=length, hotter=hotter)

    def _answer_task(self, question, source, gen, length=None, hotter=False):
        if gen != self._answer_gen:
            return
        self.after(0, lambda: self.ui.set_generating(True))
        use_search = source != "screenshot" and should_search_now(question, self.research)
        if use_search:
            self.add_text("[SYSTEM] Checking the web for this question.")
        last = self.history.current()
        last_text = card_plain_text(last) if last else ""
        on_token = self._token_sink()
        max_tokens = self.session.max_tokens
        if length:
            max_tokens = LENGTH_TOKENS.get(length, max_tokens)
        temperature = 0.75 if hotter else None
        if source == "chat":
            raw = self.llm.chat_reply(
                question,
                transcript_tail=self.gate.recent_window(),
                last_card_text=last_text,
                system_prompt=with_turn_coaching(
                    self.system_prompt, question, mode=self.session.mode
                ),
                on_token=on_token,
            )
        else:
            raw = self.llm.complete_messages(
                build_spoken_messages(
                    with_turn_coaching(
                        self.system_prompt, question, mode=self.session.mode
                    ),
                    question,
                    transcript_tail=self.gate.recent_window(),
                    last_card_text=last_text,
                ),
                max_tokens=max_tokens,
                on_token=on_token,
                on_complete=lambda _t: None,
                use_browser_search=use_search,
                model_ids=self.llm.model_ids,
                temperature=temperature,
            )
        if gen != self._answer_gen:
            return
        card = parse_answer_card(raw, source=source, fallback_question=question)
        self.after(0, lambda c=card, g=gen: self._show_card(c, g))

    def _show_card(self, card, gen=None):
        if gen is not None and gen != self._answer_gen:
            return
        self.ui.set_generating(False)
        if not card.answer and not card.code:
            self.add_text("[ERROR]: All providers failed.")
            return
        self.history.add(card)
        meta = "{}  |  Q{}".format(
            read_label(card.answer or card_plain_text(card)),
            len(self.history),
        )
        self.ui.show_card(card, self.history.index, len(self.history), meta=meta)
        if getattr(self.session, "save_transcript", True):
            append_card(self.notes_dir, card)
        append_event(
            self.notes_dir,
            new_event(
                "card",
                elapsed_s=time.time() - self._started,
                question=getattr(card, "question", ""),
                source=getattr(card, "source", ""),
            ),
        )

    def _card_meta(self, card):
        if card is None:
            return ""
        return "{}  |  Q{}".format(
            read_label(card.answer or card_plain_text(card)),
            len(self.history),
        )

    def show_prev(self):
        card = self.history.prev()
        self.ui.show_card(card, self.history.index, len(self.history), meta=self._card_meta(card))

    def show_next(self):
        card = self.history.next()
        self.ui.show_card(card, self.history.index, len(self.history), meta=self._card_meta(card))

    def clear_answer(self):
        self.history.clear()
        self.ui.show_card(None)

    def copy_card(self):
        card = self.history.current()
        if card is None:
            return
        self.clipboard_clear()
        self.clipboard_append(card_plain_text(card))
        self.add_text("[SYSTEM] Copied answer.")

    def copy_code(self):
        card = self.history.current()
        if card is None or not card.code:
            self.add_text("[SYSTEM] No code on this card.")
            return
        self.clipboard_clear()
        self.clipboard_append(card.code)
        self.add_text("[SYSTEM] Copied code.")

    def edit_session(self):
        updated = show_edit_session(self, self.session)
        self._apply_session(updated)

    def _apply_session(self, session):
        old_terms = list(self._keyterms)
        old_lang = getattr(self.session, "language", "en") or "en"
        self.session = session
        save_last_session(session)
        self.auto_answer = bool(session.auto_answer)
        self.self_listening = bool(session.transcribe_self)
        session.research_block = render_live_block(self.profile, self.research, self.prep)
        session.research_terms = extra_keyterms(self.research, self.prep, self.profile)
        self.system_prompt = build_system_prompt(session, research_block=session.research_block)
        self.screen_prompt = build_screen_system_prompt(session)
        self.llm.set_session(session)
        self._keyterms = keyterms_for_session(session, extra_terms=session.research_terms)
        self.ui.set_auto(self.auto_answer)
        self.ui.set_self_listen(self.self_listening)
        self.ui.set_auto_screen(bool(session.auto_screen_context))
        self.avatar_interviewer.bind_job(session, research_block=session.research_block)
        new_lang = getattr(session, "language", "en") or "en"
        if self._keyterms != old_terms or new_lang != old_lang:
            self._restart_listen = True
            self.add_text("[SYSTEM] Session updated. Refreshing interviewer capture.")
        else:
            self.add_text("[SYSTEM] Session updated.")

    def open_notes(self):
        try:
            os.startfile(self.notes_dir)
        except Exception as exc:
            self.add_text("[SYSTEM] Could not open notes folder: {}".format(exc))

    def trigger_solve_screen(self, question=""):
        self.add_text("[SYSTEM] Capturing screen...")
        threading.Thread(target=self._screenshot_task, args=(question or "On-screen coding problem",), daemon=True).start()

    def _screenshot_task(self, question=""):
        self.after(0, lambda: self.ui.set_generating(True))
        try:
            overlay_hwnds = []
            try:
                overlay_hwnds.append(int(self.winfo_id()))
            except Exception:
                pass
            hwnd = pick_target_hwnd(overlay_hwnds, self._last_hwnd)
            if hwnd:
                self._last_hwnd = hwnd
            image, method = capture_target(
                hwnd,
                screen_target=getattr(self.session, "screen_target", "foreground") or "foreground",
            )
            digest = average_hash(image) if image is not None else ""
            if not self.screen_gate.allow(question, digest):
                self.add_text("[SYSTEM] Screen skipped (duplicate or cooldown).")
                self.after(0, lambda: self.ui.set_generating(False))
                return
            frame, _jpeg = prepare_jpeg(image)
            append_event(
                self.notes_dir,
                new_event(
                    "screen",
                    elapsed_s=time.time() - self._started,
                    width=frame.size[0],
                    height=frame.size[1],
                    hash=digest,
                    method=method,
                    status="ok",
                ),
            )
            raw = self.llm.complete_vision(frame, system_prompt=self.screen_prompt)
            card = parse_answer_card(raw, source="screenshot", fallback_question=question or "On-screen coding problem")
            self.after(0, lambda: self._show_card(card))
        except Exception as exc:
            self.add_text("[ERROR (Screen Setup)]: {}".format(exc))
            try:
                if question:
                    self._start_answer(question, "spoken")
                    return
            except Exception:
                pass
            self.after(0, lambda: self.ui.set_generating(False))

    def toggle_auto_screen(self):
        self.session.auto_screen_context = not bool(self.session.auto_screen_context)
        self.ui.set_auto_screen(self.session.auto_screen_context)
        self.add_text("[SYSTEM] Auto Screen {}".format("ON" if self.session.auto_screen_context else "OFF"))

    def open_workspace(self):
        show_workspace_window(self, getattr(self.session, "profile_id", "") or self.profile.profile_id)

    def open_debrief(self):
        payload = load_json(os.path.join(self.notes_dir, "debrief.json"))
        show_debrief_window(
            self,
            self.notes_dir,
            payload=payload,
            on_generate=lambda path: threading.Thread(target=self._run_debrief, daemon=True).start(),
            on_practice=lambda scenario: self._start_practice(scenario),
        )

    def _start_practice(self, scenario=None):
        choice = show_practice_dialog(self, self.session)
        if choice is None and scenario:
            choice = {"scenario": scenario, "difficulty": "medium", "count": 6, "mode": "take"}
        if choice is None:
            self.toggle_avatar_interview()
            return
        self.session.transcribe_self = True
        self.self_listening = True
        self.ui.set_self_listen(True)
        self._practice = choice
        self.avatar_interviewer.bind_job(
            self.session,
            research_block=getattr(self.session, "research_block", ""),
            scenario=choice.get("scenario") or "",
            questions=pick_practice_questions(self.prep, choice.get("scenario") or "general", choice.get("count") or 6),
        )
        self.avatar_interviewer.toggle(enable_listening=self._ensure_listening)

    def end_session(self):
        write_status(self.notes_dir, debrief_status="running")
        threading.Thread(target=self._write_notes, daemon=True).start()
        threading.Thread(target=self._run_debrief, daemon=True).start()
        self.add_text("[SYSTEM] Writing notes and debrief...")

    def _run_debrief(self):
        def complete(messages):
            return self.llm.complete_messages(
                messages, max_tokens=700, on_token=lambda _c: None, on_complete=lambda _t: None
            )

        try:
            payload = generate_debrief(
                self.notes_dir,
                complete_fn=complete,
                company=self.session.company,
                title=self.session.title,
            )
            append_session_summary(
                self.profile.profile_id,
                {
                    "date": time.strftime("%Y-%m-%d"),
                    "session_type": "practice" if self._practice else "live",
                    "estimated_trend": payload.get("estimated_trend"),
                    "strongest": payload.get("strongest"),
                    "weakest": payload.get("weakest"),
                    "debrief_status": payload.get("status"),
                    "session_dir": self.notes_dir,
                },
            )
            self.after(0, lambda: show_debrief_window(self, self.notes_dir, payload=payload, on_practice=self._start_practice))
        except Exception as exc:
            self.add_text("[SYSTEM] Debrief failed: {}".format(exc))

    def _write_notes(self):
        transcript = read_transcript(self.notes_dir)
        if not transcript.strip():
            self.add_text("[SYSTEM] No transcript yet. Folder: {}".format(self.notes_dir))
            return
        markdown = ""
        try:
            markdown = self.llm.complete_messages(
                notes_messages(transcript, self.session.company, self.session.title),
                max_tokens=500,
                on_token=lambda _c: None,
                on_complete=lambda _t: None,
                model_ids=self.llm.model_ids,
            ) or ""
        except Exception as exc:
            self.add_text("[SYSTEM] Notes LLM failed: {}".format(exc))
        if not markdown.strip():
            markdown = fallback_notes(
                transcript, self.session.company, self.session.title
            )
        path = write_notes_file(self.notes_dir, markdown)
        self.add_text("[SYSTEM] Notes saved: {}".format(path))

    def quit_app(self, *args):
        now = time.time()
        if now - self._quit_armed_at > 2.0:
            self._quit_armed_at = now
            self.add_text("[SYSTEM] Press F10 again to end and quit")
            return
        self._end_and_quit()

    def _end_and_quit(self):
        if getattr(self, "_quitting", False):
            return
        self._quitting = True
        self._running = False
        self.is_listening = False
        self.self_listening = False
        try:
            self.ui.persist_geometry()
        except Exception:
            pass
        try:
            write_status(self.notes_dir, debrief_status="pending")
            append_event(self.notes_dir, new_event("debrief_status", status="pending"))
        except Exception:
            pass
        try:
            self._write_notes()
        except Exception:
            pass
        try:
            self.avatar_interviewer.close()
        except Exception:
            pass
        try:
            keyboard.unhook_all()
        except Exception:
            pass
        try:
            self.withdraw()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass
        try:
            if self._log_handle is not None:
                self._log_handle.close()
        except Exception:
            pass


if __name__ == "__main__":
    if _STDIO_HIDDEN:
        ensure_session_dirs()
        _redirect_stdio(os.path.join(SESSIONS_DIR, "overlay-boot.log"))
    print("[SYSTEM] botInterview starting...", flush=True)
    parser = argparse.ArgumentParser(description="Stealth interview copilot plus optional digital avatar")
    parser.add_argument("--give", action="store_true", help="Start with the avatar as candidate.")
    parser.add_argument("--quick", action="store_true", help="Skip the Create Session dialog.")
    args = parser.parse_args()
    _overlay_lock = acquire_overlay_lock()
    session = load_last_session()
    start_mock = False
    bootstrap = tk.Tk()
    if not args.quick:
        print("[SYSTEM] Opening Create Session. Look for a window titled Create Session.", flush=True)
        action, picked = show_session_dialog(bootstrap, session, on_import_job=import_job_with_llm)
        if action is None:
            try:
                bootstrap.destroy()
            except Exception:
                pass
            sys.exit(0)
        session = picked
        start_mock = action == "mock"
        save_last_session(session)
    try:
        bootstrap.destroy()
    except Exception:
        pass
    print("[SYSTEM] Starting stealth overlay.", flush=True)
    print(
        "[SYSTEM] Look for a dark rounded bar at the TOP of the screen. Create Session is gone; documents are not on the overlay.",
        flush=True,
    )
    app = AssistantOverlay(session, start_mock=start_mock, start_give=args.give)
    print("[SYSTEM] Live save: {}".format(transcript_path(app.notes_dir)), flush=True)
    app.mainloop()
