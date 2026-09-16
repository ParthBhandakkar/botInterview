"""
avatar_portrait.py — Sitting clip idle, MuseTalk frames while speaking.

No lip-band warp and no talking.avi paste. Overlay never runs a second face model.
"""

import threading
import time
from typing import List, Optional

from PIL import Image

from identity import portrait_path, sitting_video_path

try:
    import cv2
except ImportError:
    cv2 = None


def load_sitting_portrait(width: int, height: int) -> Optional[Image.Image]:
    path = portrait_path()
    if not path:
        return None
    img = Image.open(path).convert("RGB")
    return _cover(img, width, height)


class SittingIdentity:
    """Loop the enrolled sitting clip; play MuseTalk frames while speaking."""

    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height
        self._frames: List[Image.Image] = []
        self._neural: List[Image.Image] = []
        self._neural_fps = 25.0
        self._neural_t0 = 0.0
        self._neural_lock = threading.Lock()
        self._index = 0
        self._last_advance = 0.0
        self.reload()

    @property
    def is_custom(self) -> bool:
        return bool(self._frames)

    def reload(self) -> None:
        self._frames = _load_video_frames(sitting_video_path(), self.width, self.height)
        if not self._frames:
            still = load_sitting_portrait(self.width, self.height)
            if still is not None:
                self._frames = [still]
        self._index = 0
        self._last_advance = 0.0
        self.clear_neural_clip()

    def set_neural_clip(self, frames: List[Image.Image], fps: float = 25.0) -> None:
        fitted = [_cover(frame, self.width, self.height) for frame in frames]
        with self._neural_lock:
            self._neural = fitted
            self._neural_fps = max(1.0, float(fps))
            self._neural_t0 = time.time()

    def clear_neural_clip(self) -> None:
        with self._neural_lock:
            self._neural = []
            self._neural_t0 = 0.0

    def frame(self, talking: bool) -> Optional[Image.Image]:
        if not self._frames:
            return None
        with self._neural_lock:
            neural = self._neural
            t0 = self._neural_t0
            fps = self._neural_fps
        if neural:
            elapsed = max(0.0, time.time() - t0)
            index = min(len(neural) - 1, int(elapsed * fps))
            return neural[index]
        if talking:
            return self._frames[self._index]
        if len(self._frames) > 1:
            now = time.time()
            if now - self._last_advance >= (1.0 / 12.0):
                self._index = (self._index + 1) % len(self._frames)
                self._last_advance = now
        return self._frames[self._index]


def _load_video_frames(path: Optional[str], width: int, height: int) -> List[Image.Image]:
    if not path or cv2 is None:
        return []
    capture = cv2.VideoCapture(path)
    if not capture.isOpened():
        return []
    frames: List[Image.Image] = []
    total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1, total // 120) if total > 120 else 1
    index = 0
    while len(frames) < 120:
        ok, bgr = capture.read()
        if not ok:
            break
        if index % step != 0:
            index += 1
            continue
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        frames.append(_cover(Image.fromarray(rgb), width, height))
        index += 1
    capture.release()
    return frames


def _cover(img: Image.Image, width: int, height: int) -> Image.Image:
    src_w, src_h = img.size
    scale = max(width / src_w, height / src_h)
    resized = img.resize((int(src_w * scale), int(src_h * scale)), Image.LANCZOS)
    left = (resized.width - width) // 2
    top = max(0, (resized.height - height) // 5)
    return resized.crop((left, top, left + width, top + height))
