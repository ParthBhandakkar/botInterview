"""
musetalk_prep.py — DWPose ONNX landmarks for MuseTalk (sidecar only).

Official MuseTalk preprocessing imports mmpose/mmcv. OpenAvatarChat replaced
that with ONNX Runtime so Windows does not need the MMLab stack. Overlay
.venv must never import this module.
"""

import logging
import os

import cv2
import numpy as np
import onnxruntime as ort
import torch
from musetalk.utils.face_detection import FaceAlignment, LandmarksType
from tqdm import tqdm

logger = logging.getLogger(__name__)

_MODEL_INPUT_SIZE = (288, 384)
_MEAN = np.array([123.675, 116.28, 103.53], dtype=np.float32)
_STD = np.array([58.395, 57.12, 57.375], dtype=np.float32)
_SIMCC_SPLIT_RATIO = 2.0
COORD_PLACEHOLDER = (0.0, 0.0, 0.0, 0.0)

_dwpose_session = None
_fa_instance = None


def _bbox_xyxy2cs(bbox, padding=1.25):
    x1, y1, x2, y2 = bbox
    center = np.array([(x1 + x2) * 0.5, (y1 + y2) * 0.5], dtype=np.float32)
    scale = np.array([(x2 - x1) * padding, (y2 - y1) * padding], dtype=np.float32)
    return center, scale


def _rotate_point(pt, angle_rad):
    sn, cs = np.sin(angle_rad), np.cos(angle_rad)
    rot_mat = np.array([[cs, -sn], [sn, cs]])
    return rot_mat @ pt


def _get_3rd_point(a, b):
    direction = a - b
    return b + np.r_[-direction[1], direction[0]]


def _get_warp_matrix(center, scale, rot, output_size):
    src_w = scale[0]
    dst_w, dst_h = output_size
    rot_rad = np.deg2rad(rot)
    src_dir = _rotate_point(np.array([0.0, src_w * -0.5]), rot_rad)
    dst_dir = np.array([0.0, dst_w * -0.5])
    src = np.zeros((3, 2), dtype=np.float32)
    src[0, :] = center
    src[1, :] = center + src_dir
    src[2, :] = _get_3rd_point(src[0, :], src[1, :])
    dst = np.zeros((3, 2), dtype=np.float32)
    dst[0, :] = [dst_w * 0.5, dst_h * 0.5]
    dst[1, :] = np.array([dst_w * 0.5, dst_h * 0.5]) + dst_dir
    dst[2, :] = _get_3rd_point(dst[0, :], dst[1, :])
    return cv2.getAffineTransform(np.float32(src), np.float32(dst))


def _top_down_affine(input_size, bbox_scale, bbox_center, img):
    w, h = input_size
    aspect_ratio = w / h
    bw, bh = bbox_scale[0], bbox_scale[1]
    if bw > bh * aspect_ratio:
        bbox_scale = np.array([bw, bw / aspect_ratio], dtype=np.float32)
    else:
        bbox_scale = np.array([bh * aspect_ratio, bh], dtype=np.float32)
    warp_mat = _get_warp_matrix(bbox_center, bbox_scale, 0, (w, h))
    img = cv2.warpAffine(img, warp_mat, (int(w), int(h)), flags=cv2.INTER_LINEAR)
    return img, bbox_scale


def _preprocess_image(img, input_size=_MODEL_INPUT_SIZE):
    h, w = img.shape[:2]
    center, scale = _bbox_xyxy2cs([0, 0, w, h], padding=1.25)
    img_warped, scale = _top_down_affine(input_size, scale, center, img)
    img_rgb = cv2.cvtColor(img_warped, cv2.COLOR_BGR2RGB)
    img_norm = (img_rgb.astype(np.float32) - _MEAN) / _STD
    img_tensor = img_norm.transpose(2, 0, 1)[None].astype(np.float32)
    return img_tensor, center, scale


def _get_simcc_maximum(simcc_x, simcc_y):
    n, k, _ = simcc_x.shape
    simcc_x_flat = simcc_x.reshape(n * k, -1)
    simcc_y_flat = simcc_y.reshape(n * k, -1)
    x_locs = np.argmax(simcc_x_flat, axis=1)
    y_locs = np.argmax(simcc_y_flat, axis=1)
    locs = np.stack((x_locs, y_locs), axis=-1).astype(np.float32)
    vals = 0.5 * (np.amax(simcc_x_flat, axis=1) + np.amax(simcc_y_flat, axis=1))
    locs[vals <= 0.0] = -1
    return locs.reshape(n, k, 2), vals.reshape(n, k)


def _postprocess_simcc(simcc_x, simcc_y, center, scale, input_size=_MODEL_INPUT_SIZE):
    locs, _scores = _get_simcc_maximum(simcc_x, simcc_y)
    keypoints = locs / _SIMCC_SPLIT_RATIO
    keypoints = keypoints / np.array(input_size, dtype=np.float32) * scale
    return keypoints + center - scale / 2


def _get_dwpose_session(onnx_path):
    global _dwpose_session
    if _dwpose_session is not None:
        return _dwpose_session
    if not os.path.isfile(onnx_path):
        return None
    _dwpose_session = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    logger.info("DWPose ONNX ready: %s", onnx_path)
    return _dwpose_session


def _get_face_alignment():
    global _fa_instance
    if _fa_instance is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"
        _fa_instance = FaceAlignment(LandmarksType._2D, flip_input=False, device=device)
    return _fa_instance


def _inference_dwpose(session, img):
    input_tensor, center, scale = _preprocess_image(img)
    input_name = session.get_inputs()[0].name
    outputs = session.run(None, {input_name: input_tensor})
    return _postprocess_simcc(outputs[0], outputs[1], center, scale)


def read_imgs(img_list):
    frames = []
    for img_path in tqdm(img_list, desc="reading images"):
        frames.append(cv2.imread(img_path))
    return frames


def get_landmark_and_bbox(img_list, onnx_path, upperbondrange=0):
    """Same crop box MuseTalk expects: DWPose face 68 + S3FD fallback."""
    frames = read_imgs(img_list)
    coords_list = []
    session = _get_dwpose_session(onnx_path)
    fa = _get_face_alignment()
    for frame in tqdm(frames, desc="landmarks"):
        bbox = fa.get_detections_for_batch(np.asarray([frame]))[0]
        if bbox is None:
            coords_list.append(COORD_PLACEHOLDER)
            continue
        if session is None:
            coords_list.append(tuple(int(v) for v in bbox))
            continue
        keypoints = _inference_dwpose(session, frame)
        face = keypoints[0][23:91].astype(np.int32)
        half_face_coord = face[29].copy()
        if upperbondrange != 0:
            half_face_coord[1] = upperbondrange + half_face_coord[1]
        half_face_dist = np.max(face[:, 1]) - half_face_coord[1]
        upper_bond = int(half_face_coord[1] - half_face_dist)
        f_landmark = (
            int(np.min(face[:, 0])),
            int(upper_bond),
            int(np.max(face[:, 0])),
            int(np.max(face[:, 1])),
        )
        x1, y1, x2, y2 = f_landmark
        if y2 - y1 <= 0 or x2 - x1 <= 0 or x1 < 0:
            coords_list.append(tuple(int(v) for v in bbox))
        else:
            coords_list.append(f_landmark)
    return coords_list, frames
