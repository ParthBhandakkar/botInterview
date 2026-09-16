"""
musetalk_runtime.py — MuseTalk 1.5 prepare + infer (sidecar process only).

Loads TMElyralab MuseTalk 1.5 (single-step latent inpainting, MIT). Overlay
never imports this file. Torch stays in .venv-musetalk.
"""

import glob
import json
import os
import pickle
import shutil
import subprocess
import sys

from identity import (
    MUSETALK_AVATAR_DIR,
    MUSETALK_VENDOR,
    musetalk_weights_dir,
    sitting_video_path,
)

if MUSETALK_VENDOR not in sys.path:
    sys.path.insert(0, MUSETALK_VENDOR)

import cv2
import numpy as np
import torch
from musetalk.models.unet import PositionalEncoding, UNet
from musetalk.models.vae import VAE
from musetalk.utils.audio_processor import AudioProcessor
from musetalk.utils.blending import get_image_blending, get_image_prepare_material
from musetalk.utils.face_parsing import FaceParsing
from musetalk.utils.utils import datagen
from tqdm import tqdm
from transformers import WhisperModel

from mouth_mask import restrict_blend_mask
from musetalk_prep import COORD_PLACEHOLDER, get_landmark_and_bbox

FPS = 20
EXTRA_MARGIN = 4
BATCH_SIZE = 16
MAX_PREP_FRAMES = 48
CACHE_TAG = "mouthv2"
EXPAND = 1.2
UPPER_BOUNDARY = 0.64


class AbsFaceParsing(FaceParsing):
    def __init__(self, resnet_path, model_pth, left_cheek_width=90, right_cheek_width=90):
        self._resnet_path = resnet_path
        self._model_pth = model_pth
        super().__init__(left_cheek_width=left_cheek_width, right_cheek_width=right_cheek_width)

    def model_init(self, resnet_path="./models/face-parse-bisent/resnet18-5c106cde.pth",
                   model_pth="./models/face-parse-bisent/79999_iter.pth"):
        return super().model_init(self._resnet_path, self._model_pth)


class MuseTalkSession:
    """Prepared sitting-clip avatar plus UNet/VAE/Whisper for one GPU process."""

    def __init__(self):
        self.weights = musetalk_weights_dir()
        if not self.weights:
            raise RuntimeError("MuseTalk weights missing under models/musetalk")
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        if torch.cuda.is_available():
            torch.backends.cudnn.benchmark = True
            torch.backends.cuda.matmul.allow_tf32 = True
        self.vae = VAE(model_path=os.path.join(self.weights, "sd-vae"), use_float16=True)
        self.unet = UNet(
            unet_config=os.path.join(self.weights, "musetalkV15", "musetalk.json"),
            model_path=os.path.join(self.weights, "musetalkV15", "unet.pth"),
            use_float16=True,
            device=self.device,
        )
        self.pe = PositionalEncoding(d_model=384).half().to(self.device)
        self.vae.vae = self.vae.vae.half().to(self.device)
        self.unet.model = self.unet.model.half().to(self.device)
        whisper_dir = os.path.join(self.weights, "whisper")
        self.audio = AudioProcessor(feature_extractor_path=whisper_dir)
        self.whisper = WhisperModel.from_pretrained(whisper_dir)
        self.whisper = self.whisper.to(device=self.device, dtype=self.unet.model.dtype).eval()
        self.whisper.requires_grad_(False)
        self.fp = AbsFaceParsing(
            os.path.join(self.weights, "face-parse-bisent", "resnet18-5c106cde.pth"),
            os.path.join(self.weights, "face-parse-bisent", "79999_iter.pth"),
        )
        self.timesteps = torch.tensor([0], device=self.device)
        self.onnx = os.path.join(self.weights, "dwpose", "dw-ll_ucoco_384.onnx")
        self._load_or_prepare()

    def _avatar_dir(self, video_path):
        stamp = "{}-{}".format(int(os.path.getmtime(video_path)), os.path.getsize(video_path))
        name = "sitting-{}-{}".format(CACHE_TAG, stamp)
        return os.path.join(MUSETALK_AVATAR_DIR, name)

    def _load_or_prepare(self):
        video = sitting_video_path()
        if not video:
            raise RuntimeError("assets/identity/sitting.avi is required for MuseTalk")
        self.avatar_dir = self._avatar_dir(video)
        latents_path = os.path.join(self.avatar_dir, "latents.pt")
        if os.path.isfile(latents_path):
            self._load_cache()
            return
        os.makedirs(self.avatar_dir, exist_ok=True)
        self._prepare(video)

    def _prepare(self, video_path):
        full_dir = os.path.join(self.avatar_dir, "full_imgs")
        mask_dir = os.path.join(self.avatar_dir, "mask")
        shutil.rmtree(full_dir, ignore_errors=True)
        os.makedirs(full_dir, exist_ok=True)
        os.makedirs(mask_dir, exist_ok=True)
        _extract_pngs(video_path, full_dir)
        img_list = sorted(glob.glob(os.path.join(full_dir, "*.png")))
        if not img_list:
            raise RuntimeError("MuseTalk could not extract frames from sitting.avi")
        coords, frames = get_landmark_and_bbox(img_list, self.onnx)
        latents = []
        kept_coords = []
        kept_frames = []
        for bbox, frame in zip(coords, frames):
            if bbox == COORD_PLACEHOLDER:
                continue
            x1, y1, x2, y2 = [int(v) for v in bbox]
            y2 = min(frame.shape[0], y2 + EXTRA_MARGIN)
            crop = frame[y1:y2, x1:x2]
            if crop.size == 0:
                continue
            resized = cv2.resize(crop, (256, 256), interpolation=cv2.INTER_LANCZOS4)
            latents.append(self.vae.get_latents_for_unet(resized))
            kept_coords.append([x1, y1, x2, y2])
            kept_frames.append(frame)
        if not latents:
            raise RuntimeError("MuseTalk found no usable face in sitting.avi")
        self.frame_list_cycle = kept_frames
        self.coord_list_cycle = kept_coords
        self.input_latent_list_cycle = latents
        self.mask_coords_list_cycle = []
        self.mask_list_cycle = []
        for i, frame in enumerate(tqdm(self.frame_list_cycle, desc="masks")):
            x1, y1, x2, y2 = self.coord_list_cycle[i]
            mask, crop_box = get_image_prepare_material(
                frame,
                [x1, y1, x2, y2],
                upper_boundary_ratio=UPPER_BOUNDARY,
                expand=EXPAND,
                fp=self.fp,
                mode="jaw",
            )
            mask = restrict_blend_mask(mask, crop_box, [x1, y1, x2, y2])
            self.mask_coords_list_cycle.append(crop_box)
            self.mask_list_cycle.append(mask)
        shutil.rmtree(full_dir, ignore_errors=True)
        os.makedirs(full_dir, exist_ok=True)
        os.makedirs(mask_dir, exist_ok=True)
        for i, frame in enumerate(self.frame_list_cycle):
            cv2.imwrite(os.path.join(full_dir, "{:08d}.png".format(i)), frame)
            cv2.imwrite(os.path.join(mask_dir, "{:08d}.png".format(i)), self.mask_list_cycle[i])
        torch.save(self.input_latent_list_cycle, os.path.join(self.avatar_dir, "latents.pt"))
        with open(os.path.join(self.avatar_dir, "coords.pkl"), "wb") as handle:
            pickle.dump(self.coord_list_cycle, handle)
        with open(os.path.join(self.avatar_dir, "mask_coords.pkl"), "wb") as handle:
            pickle.dump(self.mask_coords_list_cycle, handle)
        with open(os.path.join(self.avatar_dir, "info.json"), "w", encoding="utf-8") as handle:
            json.dump({"video": video_path, "frames": len(self.frame_list_cycle)}, handle)

    def _load_cache(self):
        full_dir = os.path.join(self.avatar_dir, "full_imgs")
        mask_dir = os.path.join(self.avatar_dir, "mask")
        self.input_latent_list_cycle = torch.load(
            os.path.join(self.avatar_dir, "latents.pt"), map_location="cpu"
        )
        with open(os.path.join(self.avatar_dir, "coords.pkl"), "rb") as handle:
            self.coord_list_cycle = pickle.load(handle)
        with open(os.path.join(self.avatar_dir, "mask_coords.pkl"), "rb") as handle:
            self.mask_coords_list_cycle = pickle.load(handle)
        frame_paths = sorted(glob.glob(os.path.join(full_dir, "*.png")))
        mask_paths = sorted(glob.glob(os.path.join(mask_dir, "*.png")))
        self.frame_list_cycle = [cv2.imread(path) for path in frame_paths]
        self.mask_list_cycle = [cv2.imread(path) for path in mask_paths]
        if not self.frame_list_cycle or len(self.frame_list_cycle) != len(self.mask_list_cycle):
            raise RuntimeError("MuseTalk avatar cache is incomplete; delete models/musetalk/avatars and retry")

    @torch.no_grad()
    def infer_to_dir(self, wav_path, out_dir):
        os.makedirs(out_dir, exist_ok=True)
        for old in glob.glob(os.path.join(out_dir, "*.jpg")):
            os.remove(old)
        dtype = self.unet.model.dtype
        features, length = self.audio.get_audio_feature(wav_path, weight_dtype=dtype)
        chunks = self.audio.get_whisper_chunk(
            features,
            self.device,
            dtype,
            self.whisper,
            length,
            fps=FPS,
            audio_padding_length_left=2,
            audio_padding_length_right=2,
        )
        gen = datagen(chunks, self.input_latent_list_cycle, BATCH_SIZE)
        idx = 0
        n_cycle = len(self.coord_list_cycle)
        for whisper_batch, latent_batch in gen:
            audio_feature_batch = self.pe(whisper_batch.to(self.device))
            latent_batch = latent_batch.to(device=self.device, dtype=dtype)
            pred = self.unet.model(
                latent_batch,
                self.timesteps,
                encoder_hidden_states=audio_feature_batch,
            ).sample
            recon = self.vae.decode_latents(pred.to(device=self.device, dtype=self.vae.vae.dtype))
            for res_frame in recon:
                bbox = self.coord_list_cycle[idx % n_cycle]
                ori = self.frame_list_cycle[idx % n_cycle].copy()
                x1, y1, x2, y2 = bbox
                try:
                    resized = cv2.resize(res_frame.astype(np.uint8), (x2 - x1, y2 - y1))
                except Exception:
                    idx += 1
                    continue
                mask = self.mask_list_cycle[idx % n_cycle]
                crop_box = self.mask_coords_list_cycle[idx % n_cycle]
                combined = get_image_blending(ori, resized, bbox, mask, crop_box)
                cv2.imwrite(
                    os.path.join(out_dir, "{:08d}.jpg".format(idx)),
                    combined,
                    [int(cv2.IMWRITE_JPEG_QUALITY), 85],
                )
                idx += 1
        return idx, FPS


def _extract_pngs(video_path, dest, fps=FPS, max_frames=MAX_PREP_FRAMES):
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        video_path,
        "-vf",
        "fps={},scale=-2:720".format(fps),
        "-frames:v",
        str(max_frames),
        os.path.join(dest, "%08d.png"),
    ]
    completed = subprocess.run(cmd, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError("ffmpeg extract failed: {}".format(completed.stderr[-400:]))
