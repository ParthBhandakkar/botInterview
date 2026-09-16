"""calendar_dialog.py — Connect, pick an event, opt in to participant research."""

import tkinter as tk

from calendar_source import (
    CALENDAR_AVAILABLE,
    SETUP_STEPS,
    connect,
    disconnect,
    event_to_dict,
    fetch_upcoming,
    has_client_json,
    has_token,
)
from stealth_overlay import harden_window

BG = "#f4f4f5"
FG = "#111827"
MUTED = "#6b7280"
WHITE = "#ffffff"


def auth_state_label(available=CALENDAR_AVAILABLE, client=False, token=False):
    if not available:
        return "Google Calendar libraries are not installed. Overlay still starts."
    if not client:
        return "Add sessions/auth/google_client.json, then Connect."
    if not token:
        return "Client JSON found. Connect to list the next 30 days."
    return "Calendar connected. Select one event."


def participant_rows(event, opted_in=None):
    opted = set(opted_in or ())
    rows = []
    for name in event.attendee_names or ():
        rows.append({"name": name, "research": name in opted})
    return rows


def selected_event_payload(event, opted_in):
    data = event_to_dict(event)
    data["researched_names"] = [name for name in event.attendee_names if name in set(opted_in or ())]
    return data


def show_calendar_dialog(parent, fetch_fn=None, connect_fn=None, disconnect_fn=None):
    """Returns an event dict or None. Never sends emails to research."""
    result = {"event": None}
    win = tk.Toplevel(parent)
    win.title("Calendar event")
    win.configure(bg=WHITE)
    win.geometry("560x520+140+80")
    win.attributes("-topmost", True)
    try:
        win.update_idletasks()
        harden_window(win.winfo_id(), no_activate=False)
    except Exception:
        pass

    status = tk.StringVar(
        value=auth_state_label(
            available=CALENDAR_AVAILABLE,
            client=has_client_json(),
            token=has_token(),
        )
    )
    tk.Label(win, textvariable=status, bg=WHITE, fg=MUTED, wraplength=520, justify="left").pack(
        anchor="w", padx=16, pady=(12, 6)
    )
    tk.Label(win, text=SETUP_STEPS, bg=WHITE, fg=MUTED, wraplength=520, justify="left", font=("Segoe UI", 8)).pack(
        anchor="w", padx=16
    )

    listbox = tk.Listbox(win, height=10)
    listbox.pack(fill="both", expand=True, padx=16, pady=8)
    events = []
    opted = {}

    def load_events():
        listbox.delete(0, tk.END)
        events.clear()
        try:
            getter = fetch_fn or fetch_upcoming
            found = getter() or []
        except Exception as exc:
            status.set("Calendar error: {}".format(exc))
            return
        events.extend(found)
        for item in events:
            listbox.insert(tk.END, "{}  {}".format(item.start, item.summary or "(no title)"))
        status.set("Select an event. Tick names only if they should be researched.")

    def do_connect():
        try:
            runner = connect_fn or connect
            runner()
            status.set("Connected.")
            load_events()
        except Exception as exc:
            status.set("Connect failed: {}".format(exc))

    def do_disconnect():
        fn = disconnect_fn or disconnect
        fn()
        listbox.delete(0, tk.END)
        events.clear()
        status.set("Disconnected. Tokens removed.")

    def choose():
        index = listbox.curselection()
        if not index:
            status.set("Select an event first.")
            return
        event = events[index[0]]
        result["event"] = selected_event_payload(event, [name for name, flag in opted.items() if flag.get()])
        win.destroy()

    btns = tk.Frame(win, bg=WHITE)
    btns.pack(fill="x", padx=16, pady=8)
    tk.Button(btns, text="Connect", command=do_connect, relief="flat", bg="#111827", fg=WHITE).pack(side="left")
    tk.Button(btns, text="Disconnect", command=do_disconnect, relief="flat").pack(side="left", padx=6)
    tk.Button(btns, text="Refresh", command=load_events, relief="flat").pack(side="left")
    tk.Button(btns, text="Use event", command=choose, relief="flat", bg="#111827", fg=WHITE).pack(side="right")
    tk.Button(btns, text="Cancel", command=win.destroy, relief="flat").pack(side="right", padx=6)

    opt_frame = tk.Frame(win, bg=WHITE)
    opt_frame.pack(fill="x", padx=16, pady=(0, 8))

    def paint_opts(_event=None):
        for child in opt_frame.winfo_children():
            child.destroy()
        opted.clear()
        index = listbox.curselection()
        if not index:
            return
        event = events[index[0]]
        tk.Label(opt_frame, text="Research these names (optional):", bg=WHITE, fg=FG).pack(anchor="w")
        for name in event.attendee_names:
            flag = tk.BooleanVar(value=False)
            opted[name] = flag
            tk.Checkbutton(opt_frame, text=name, variable=flag, bg=WHITE).pack(anchor="w")

    listbox.bind("<<ListboxSelect>>", paint_opts)
    if has_token() and CALENDAR_AVAILABLE:
        try:
            load_events()
        except Exception:
            pass
    win.transient(parent)
    win.wait_window()
    return result["event"]
