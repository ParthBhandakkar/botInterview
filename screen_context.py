"""screen_context.py — Event-driven foreground capture. Images stay in memory."""

import ctypes
import hashlib
import time
from ctypes import wintypes
from io import BytesIO

from interview_coach import question_kind
from PIL import Image, ImageGrab

try:
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
except (AttributeError, OSError):
    user32 = None
    gdi32 = None

PW_RENDERFULLCONTENT = 2
SCREEN_KINDS = frozenset(("coding", "system_design"))
DEICTIC = (
    "on the screen",
    "on screen",
    "this code",
    "this error",
    "this stack",
    "this spreadsheet",
    "this diagram",
    "this table",
    "this document",
    "look at this",
    "what you see",
    "the problem here",
)
COOLDOWN_S = 8
MAX_EDGE = 1280


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class ScreenGate:
    def __init__(self, cooldown_s=COOLDOWN_S):
        self.cooldown_s = cooldown_s
        self._last_hash = ""
        self._last_question = ""
        self._last_at = 0.0
        self.captures = 0

    def allow(self, question, image_hash, now=None):
        current = now if now is not None else time.time()
        if question and question == self._last_question:
            return False
        if image_hash and image_hash == self._last_hash:
            return False
        if self._last_at and current - self._last_at < self.cooldown_s:
            return False
        self._last_question = question or ""
        self._last_hash = image_hash or ""
        self._last_at = current
        self.captures += 1
        return True


def needs_screen_context(question):
    kind = question_kind(question)
    if kind in SCREEN_KINDS:
        return True
    lowered = (question or "").lower()
    return any(part in lowered for part in DEICTIC)


def average_hash(image, size=8):
    gray = image.convert("L").resize((size, size))
    raw = gray.get_flattened_data() if hasattr(gray, "get_flattened_data") else gray.getdata()
    pixels = list(raw)
    mean = sum(pixels) / max(1, len(pixels))
    bits = "".join("1" if pixel > mean else "0" for pixel in pixels)
    return hashlib.sha1(bits.encode("ascii")).hexdigest()[:16]


def prepare_jpeg(image, max_edge=MAX_EDGE, quality=70):
    frame = image.convert("RGB")
    width, height = frame.size
    scale = min(1.0, float(max_edge) / max(width, height, 1))
    if scale < 1.0:
        frame = frame.resize((max(1, int(width * scale)), max(1, int(height * scale))))
    buf = BytesIO()
    frame.save(buf, format="JPEG", quality=quality)
    return frame, buf.getvalue()


def _window_rect(hwnd):
    rect = ctypes.wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return (rect.left, rect.top, rect.right, rect.bottom)


def capture_print_window(hwnd):
    if user32 is None or gdi32 is None or not hwnd:
        return None
    rect = _window_rect(hwnd)
    if not rect:
        return None
    left, top, right, bottom = rect
    width = max(1, right - left)
    height = max(1, bottom - top)
    hwnd_dc = user32.GetWindowDC(hwnd)
    if not hwnd_dc:
        return None
    memory_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    bitmap = gdi32.CreateCompatibleBitmap(hwnd_dc, width, height)
    gdi32.SelectObject(memory_dc, bitmap)
    ok = user32.PrintWindow(hwnd, memory_dc, PW_RENDERFULLCONTENT)
    image = None
    if ok:
        header = BITMAPINFOHEADER()
        header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        header.biWidth = width
        header.biHeight = -height
        header.biPlanes = 1
        header.biBitCount = 32
        buf = ctypes.create_string_buffer(width * height * 4)
        gdi32.GetDIBits(memory_dc, bitmap, 0, height, buf, ctypes.byref(header), 0)
        image = Image.frombuffer("RGB", (width, height), buf, "raw", "BGRX", 0, 1)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memory_dc)
    user32.ReleaseDC(hwnd, hwnd_dc)
    return image


def capture_bbox(bbox):
    if not bbox:
        return None
    return ImageGrab.grab(bbox=bbox)


def foreground_hwnd():
    if user32 is None:
        return 0
    return int(user32.GetForegroundWindow() or 0)


def pick_target_hwnd(overlay_hwnds=None, previous_hwnd=None):
    current = foreground_hwnd()
    ours = set(int(item) for item in (overlay_hwnds or ()) if item)
    if current and current not in ours:
        return current
    if previous_hwnd and int(previous_hwnd) not in ours:
        return int(previous_hwnd)
    return 0


def capture_target(hwnd, screen_target="foreground", monitor_bbox=None):
    """PrintWindow first, then ImageGrab bbox. Never writes files."""
    image = None
    method = "none"
    if screen_target != "monitor" and hwnd:
        image = capture_print_window(hwnd)
        method = "printwindow" if image is not None else "none"
    if image is None:
        bbox = None
        if screen_target == "monitor":
            bbox = monitor_bbox
        elif hwnd:
            bbox = _window_rect(hwnd)
        image = capture_bbox(bbox) if bbox else ImageGrab.grab()
        method = "grab"
    return image, method
