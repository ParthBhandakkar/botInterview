"""
identity.py — Local identity files for the live clone.

Required under assets/identity/: front portrait, idle sitting clip, voice.wav.
Idle playback uses sitting.avi. While speaking, MuseTalk 1.5 re-dubs that clip
from the dots.tts-mf clone. TTS weights live under models/dots-tts-mf.
MuseTalk 1.5 lives under models/musetalk and runs in .venv-musetalk.
"""

import os
import wave

ROOT = os.path.dirname(os.path.abspath(__file__))
IDENTITY_DIR = os.path.join(ROOT, "assets", "identity")
MODELS_DIR = os.path.join(ROOT, "models")
HF_HOME = os.path.join(MODELS_DIR, "huggingface")
DOTS_DIR = os.path.join(MODELS_DIR, "dots-tts-mf")
DOTS_VENV_PYTHON = os.path.join(ROOT, ".venv-dots", "Scripts", "python.exe")
MUSETALK_DIR = os.path.join(MODELS_DIR, "musetalk")
MUSETALK_VENDOR = os.path.join(ROOT, "vendor", "MuseTalk")
MUSETALK_VENV_PYTHON = os.path.join(ROOT, ".venv-musetalk", "Scripts", "python.exe")
MUSETALK_AVATAR_DIR = os.path.join(MUSETALK_DIR, "avatars")

PORTRAIT_CANDIDATES = (
    os.path.join(IDENTITY_DIR, "portrait.jpg"),
    os.path.join(IDENTITY_DIR, "portrait.png"),
    os.path.join(ROOT, "avatar.png"),
    os.path.join(ROOT, "assets", "avatar.png"),
)
VIDEO_CANDIDATES = (
    os.path.join(IDENTITY_DIR, "sitting.avi"),
    os.path.join(IDENTITY_DIR, "sitting.mp4"),
    os.path.join(IDENTITY_DIR, "idle.avi"),
    os.path.join(IDENTITY_DIR, "idle.mp4"),
)
VOICE_CANDIDATES = (
    os.path.join(IDENTITY_DIR, "voice.wav"),
    os.path.join(IDENTITY_DIR, "voice.mp3"),
)

# dots.tts cloning is zero-shot: ~10s of matching audio+transcript is the
# recommended prompt. Longer clips do not improve similarity and can overflow
# the 500-patch generation budget.
DOTS_PROMPT_SECONDS = 10.0


def ensure_identity_dirs():
    os.makedirs(IDENTITY_DIR, exist_ok=True)
    os.makedirs(HF_HOME, exist_ok=True)
    os.makedirs(DOTS_DIR, exist_ok=True)
    os.makedirs(MUSETALK_DIR, exist_ok=True)
    os.makedirs(MUSETALK_AVATAR_DIR, exist_ok=True)
    os.environ["HF_HOME"] = HF_HOME
    os.environ["HF_HUB_CACHE"] = os.path.join(HF_HOME, "hub")
    os.environ["HUGGINGFACE_HUB_CACHE"] = os.path.join(HF_HOME, "hub")
    os.environ["TRANSFORMERS_CACHE"] = os.path.join(HF_HOME, "transformers")
    os.environ["HF_HUB_DISABLE_XET"] = "1"


def dots_python():
    if os.path.isfile(DOTS_VENV_PYTHON):
        return DOTS_VENV_PYTHON
    return None


def musetalk_python():
    if os.path.isfile(MUSETALK_VENV_PYTHON):
        return MUSETALK_VENV_PYTHON
    return None


def musetalk_vendor_dir():
    marker = os.path.join(MUSETALK_VENDOR, "musetalk", "models", "unet.py")
    if os.path.isfile(marker):
        return MUSETALK_VENDOR
    return None


def musetalk_weights_dir():
    unet = os.path.join(MUSETALK_DIR, "musetalkV15", "unet.pth")
    cfg = os.path.join(MUSETALK_DIR, "musetalkV15", "musetalk.json")
    vae_dir = os.path.join(MUSETALK_DIR, "sd-vae")
    whisper_dir = os.path.join(MUSETALK_DIR, "whisper")
    face_dir = os.path.join(MUSETALK_DIR, "face-parse-bisent")
    vae_ok = os.path.isfile(os.path.join(vae_dir, "config.json")) and os.path.isfile(
        os.path.join(vae_dir, "diffusion_pytorch_model.safetensors")
    )
    whisper_ok = os.path.isfile(os.path.join(whisper_dir, "config.json")) and os.path.isfile(
        os.path.join(whisper_dir, "model.safetensors")
    )
    face_ok = os.path.isfile(os.path.join(face_dir, "79999_iter.pth")) and os.path.isfile(
        os.path.join(face_dir, "resnet18-5c106cde.pth")
    )
    if os.path.isfile(unet) and os.path.isfile(cfg) and vae_ok and whisper_ok and face_ok:
        return MUSETALK_DIR
    return None


def dots_local_dir():
    required = (
        "model.safetensors",
        "vocoder.safetensors",
        "speaker_encoder.safetensors",
        "config.json",
        "tokenizer_config.json",
    )
    if all(os.path.isfile(os.path.join(DOTS_DIR, name)) for name in required):
        return DOTS_DIR
    return None


def portrait_path():
    for path in PORTRAIT_CANDIDATES:
        if os.path.isfile(path):
            return path
    return None


def sitting_video_path():
    for path in VIDEO_CANDIDATES:
        if os.path.isfile(path):
            return path
    return None


def voice_path():
    for path in VOICE_CANDIDATES:
        if os.path.isfile(path):
            return path
    return None


def dots_clone_voice_path():
    """First ~10s of the enrollment wav for the dots.tts sidecar."""
    raw = voice_path()
    if not raw:
        return None
    seconds = _wav_seconds(raw)
    if seconds is None:
        return raw
    if seconds <= DOTS_PROMPT_SECONDS + 0.25:
        return raw
    dest = os.path.join(IDENTITY_DIR, "voice_dots_prompt.wav")
    _trim_wav_to_seconds(raw, dest, DOTS_PROMPT_SECONDS)
    return dest


def default_portrait_save_path():
    ensure_identity_dirs()
    return os.path.join(IDENTITY_DIR, "portrait.jpg")


def default_video_save_path():
    ensure_identity_dirs()
    return os.path.join(IDENTITY_DIR, "sitting.avi")


def default_voice_save_path():
    ensure_identity_dirs()
    return os.path.join(IDENTITY_DIR, "voice.wav")


def _wav_seconds(path):
    try:
        with wave.open(path, "rb") as handle:
            rate = handle.getframerate() or 1
            return handle.getnframes() / float(rate)
    except Exception:
        return None


def _trim_wav_to_seconds(src, dest, seconds):
    with wave.open(src, "rb") as handle:
        params = handle.getparams()
        need = max(1, int(seconds * params.framerate))
        pcm = handle.readframes(need)
    if not pcm:
        return
    with wave.open(dest, "wb") as handle:
        handle.setparams(params)
        handle.writeframes(pcm)


ensure_identity_dirs()
