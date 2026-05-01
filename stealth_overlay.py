"""
stealth_overlay.py — Stealth Tkinter Overlay

Features:
- WDA_EXCLUDEFROMCAPTURE: Invisible to screen sharing, screenshots, OBS
- Semi-transparent dark overlay with color-coded text
- Draggable, always-on-top, no taskbar presence
- Thread-safe text updates via message queue
- Resizable and toggleable visibility
"""

import tkinter as tk
import ctypes
from ctypes import wintypes
import queue

# Windows API constants
WDA_EXCLUDEFROMCAPTURE = 0x00000011
WDA_MONITOR = 0x00000001
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080  # Hide from taskbar/Alt-Tab
WS_EX_LAYERED = 0x00080000

# Load user32.dll with error tracking
user32 = ctypes.WinDLL('user32', use_last_error=True)
user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongW.restype = ctypes.c_long
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND


class StealthOverlay(tk.Tk):
    """
    A stealth overlay window that is:
    - Invisible to screen capture/sharing
    - Always on top
    - Hidden from taskbar and Alt-Tab
    - Draggable
    - Semi-transparent
    """

    def __init__(self, width=700, height=300, opacity=0.88):
        super().__init__()

        self.title("StealthOverlay")
        self.geometry(f"{width}x{height}+50+50")
        self.attributes('-topmost', True)
        self.attributes('-alpha', opacity)
        self.configure(bg='#0d0d0d')
        self.overrideredirect(True)  # Remove window decorations

        # Message queue for thread-safe text updates
        self._msg_queue = queue.Queue()

        # Track visibility and size states
        self._visible = True
        self._compact = False
        self._normal_geometry = f"{width}x{height}"

        # --- UI Layout ---

        # Top status bar
        self._status_frame = tk.Frame(self, bg='#1a1a1a', height=24)
        self._status_frame.pack(fill='x', side='top')
        self._status_frame.pack_propagate(False)

        self._status_label = tk.Label(
            self._status_frame,
            text="● STEALTH READY",
            font=('Consolas', 9),
            bg='#1a1a1a',
            fg='#555555',
            anchor='w',
            padx=8
        )
        self._status_label.pack(fill='x', expand=True)

        # Main text display
        self._text_frame = tk.Frame(self, bg='#0d0d0d')
        self._text_frame.pack(expand=True, fill='both')

        self.text_display = tk.Text(
            self._text_frame,
            font=('Consolas', 12, 'bold'),
            bg='#0d0d0d',
            fg='#ffffff',
            wrap=tk.WORD,
            borderwidth=0,
            highlightthickness=0,
            padx=12,
            pady=8,
            insertbackground='#0d0d0d',  # Hide cursor
            cursor='arrow',
            state=tk.NORMAL,
            spacing1=2,
            spacing3=2,
        )
        self.text_display.pack(expand=True, fill='both')

        # Scrollbar (thin, dark)
        scrollbar = tk.Scrollbar(self.text_display, orient='vertical',
                                  command=self.text_display.yview, width=6)
        scrollbar.pack(side='right', fill='y')
        self.text_display.configure(yscrollcommand=scrollbar.set)

        # --- Text Tags (Color Coding) ---
        self.text_display.tag_config("system", foreground="#666666")        # Dark grey
        self.text_display.tag_config("status", foreground="#888888")        # Light grey
        self.text_display.tag_config("transcript", foreground="#00d4ff")    # Bright cyan
        self.text_display.tag_config("transcript_sys", foreground="#ff9500") # Orange for system audio
        self.text_display.tag_config("ai", foreground="#39ff14")            # Neon green
        self.text_display.tag_config("ai_header", foreground="#ffff00")     # Yellow header
        self.text_display.tag_config("error", foreground="#ff4444")         # Red
        self.text_display.tag_config("separator", foreground="#333333")     # Dark separator

        # --- Drag Support ---
        self._drag_x = 0
        self._drag_y = 0
        self.text_display.bind("<ButtonPress-1>", self._start_drag)
        self.text_display.bind("<B1-Motion>", self._do_drag)
        self._status_frame.bind("<ButtonPress-1>", self._start_drag)
        self._status_frame.bind("<B1-Motion>", self._do_drag)
        self._status_label.bind("<ButtonPress-1>", self._start_drag)
        self._status_label.bind("<B1-Motion>", self._do_drag)

        # --- Resize Support (drag bottom-right corner) ---
        self._resize_grip = tk.Frame(self, bg='#333333', width=12, height=12, cursor='sizing')
        self._resize_grip.place(relx=1.0, rely=1.0, anchor='se')
        self._resize_grip.bind("<ButtonPress-1>", self._start_resize)
        self._resize_grip.bind("<B1-Motion>", self._do_resize)

        # Schedule stealth setup after window is fully created
        self.after(200, self._setup_stealth)

        # Start the display update loop
        self.after(30, self._process_queue)

    def _setup_stealth(self):
        """Apply Windows API stealth flags."""
        try:
            # Get the actual top-level window handle
            hwnd = self._get_hwnd()
            print(f"[DEBUG] HWND obtained: {hwnd}")

            # 1. Hide from screen capture (Zoom, Teams, Meet, OBS, screenshots)
            result = user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
            if result:
                self._update_status("● STEALTH ACTIVE — Invisible to screen capture", "#39ff14")
                self.add_text("[STEALTH] Window hidden from screen sharing & screenshots", "system")
                print("[DEBUG] STEALTH: WDA_EXCLUDEFROMCAPTURE set successfully")
            else:
                error = ctypes.get_last_error()
                print(f"[DEBUG] STEALTH: SetWindowDisplayAffinity failed, error={error}")
                self._update_status(f"● STEALTH PARTIAL — Err {error}", "#ff9500")
                self.add_text(f"[STEALTH] SetWindowDisplayAffinity failed (error {error}). "
                              "Trying WDA_MONITOR fallback...", "error")
                # Fallback: WDA_MONITOR makes it show as black rectangle in captures
                user32.SetWindowDisplayAffinity(hwnd, WDA_MONITOR)

            # 2. Hide from Alt-Tab and taskbar
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_TOOLWINDOW)
            print("[DEBUG] STEALTH: Hidden from Alt-Tab")

        except Exception as e:
            self._update_status("● STEALTH FAILED", "#ff4444")
            self.add_text(f"[STEALTH] Error: {e}", "error")
            print(f"[DEBUG] STEALTH ERROR: {e}")

    def _get_hwnd(self):
        """Get the correct HWND for the tkinter window."""
        self.update_idletasks()  # Ensure window is fully created
        inner_hwnd = self.winfo_id()
        print(f"[DEBUG] Inner HWND (winfo_id): {inner_hwnd}")

        # Walk up to find the top-level window
        hwnd = inner_hwnd
        parent = user32.GetParent(hwnd)
        while parent:
            hwnd = parent
            parent = user32.GetParent(hwnd)
            print(f"[DEBUG] Walking up: hwnd={hwnd}, parent={parent}")

        # For overrideredirect windows, winfo_id may already be the top-level
        if hwnd == inner_hwnd:
            print(f"[DEBUG] No parent found, using inner HWND directly")

        return hwnd

    def _update_status(self, text, color="#555555"):
        """Update the status bar (thread-safe via after)."""
        try:
            self.after(0, lambda: self._status_label.config(text=text, fg=color))
        except Exception:
            pass

    def _start_drag(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def _do_drag(self, event):
        x = self.winfo_x() + (event.x - self._drag_x)
        y = self.winfo_y() + (event.y - self._drag_y)
        self.geometry(f"+{x}+{y}")

    def _start_resize(self, event):
        self._resize_start_x = event.x_root
        self._resize_start_y = event.y_root
        self._resize_start_w = self.winfo_width()
        self._resize_start_h = self.winfo_height()

    def _do_resize(self, event):
        new_w = max(300, self._resize_start_w + (event.x_root - self._resize_start_x))
        new_h = max(100, self._resize_start_h + (event.y_root - self._resize_start_y))
        self.geometry(f"{new_w}x{new_h}")

    def add_text(self, text, tag=None, end="\n"):
        """Thread-safe: queue text for display."""
        self._msg_queue.put((text, tag, end))
        # Console debug output (safe for Windows cp1252)
        try:
            print(text.encode('ascii', errors='replace').decode('ascii'), end=end, flush=True)
        except Exception:
            pass

    def _process_queue(self):
        """Process queued messages and update display."""
        try:
            count = 0
            while count < 50:
                msg, tag, end = self._msg_queue.get_nowait()
                if tag:
                    self.text_display.insert(tk.END, msg + end, tag)
                else:
                    self.text_display.insert(tk.END, msg + end)
                self.text_display.see(tk.END)
                count += 1
        except queue.Empty:
            pass
        except tk.TclError:
            return

        try:
            line_count = int(self.text_display.index('end-1c').split('.')[0])
            if line_count > 500:
                self.text_display.delete('1.0', f'{line_count - 400}.0')
        except Exception:
            pass

        try:
            self.after(30, self._process_queue)
        except tk.TclError:
            pass

    def clear_display(self):
        """Clear all text from display (thread-safe)."""
        def _clear():
            try:
                self.text_display.delete('1.0', tk.END)
            except Exception:
                pass
        self.after(0, _clear)
        self.add_text("[SYSTEM] Display cleared", "system")

    def toggle_visibility(self):
        """Toggle overlay visibility (thread-safe)."""
        def _toggle():
            try:
                if self._visible:
                    self.withdraw()
                    self._visible = False
                else:
                    self.deiconify()
                    self._visible = True
            except Exception:
                pass
        self.after(0, _toggle)

    def set_listening_state(self, is_listening):
        """Update visual state based on listening mode."""
        if is_listening:
            self._update_status("● LISTENING — Recording active", "#00d4ff")
        else:
            self._update_status("● STEALTH ACTIVE — Paused", "#39ff14")

    def show_separator(self):
        """Add a visual separator line."""
        self.add_text("─" * 60, "separator")
