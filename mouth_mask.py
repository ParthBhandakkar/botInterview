"""
mouth_mask.py — Keep MuseTalk paste on the lips only (overlay-safe, no torch).

MuseTalk's UNet still generates a full 256 face crop. The blend mask decides
what of that crop is pasted. A jaw-mode mask plus expand=1.5 replaces beard,
cheeks, and often the eyes. This zeros everything outside a mouth band.
"""

import cv2
import numpy as np

MOUTH_FROM = 0.62
MOUTH_TO = 0.84
MOUTH_X_INSET = 0.20


def restrict_blend_mask(
    mask,
    crop_box,
    face_box,
    mouth_from=MOUTH_FROM,
    mouth_to=MOUTH_TO,
    x_inset=MOUTH_X_INSET,
):
    """Zero the blend mask except a band around the mouth inside the face box."""
    if mask is None:
        return mask
    x, y, x2, y2 = [int(v) for v in face_box]
    x_s, y_s, _x_e, _y_e = [int(v) for v in crop_box]
    out = np.array(mask, copy=True)
    face_h = max(1, y2 - y)
    face_w = max(1, x2 - x)
    top = max(0, int(y + face_h * mouth_from) - y_s)
    bot = max(0, int(y + face_h * mouth_to) - y_s)
    left = max(0, int(x + face_w * x_inset) - x_s)
    right = max(0, int(x + face_w * (1.0 - x_inset)) - x_s)
    out[:top] = 0
    if bot < out.shape[0]:
        out[bot:] = 0
    out[:, :left] = 0
    if right < out.shape[1]:
        out[:, right:] = 0
    k = max(3, (out.shape[1] // 18) * 2 + 1)
    return cv2.GaussianBlur(out, (k, k), 0)
