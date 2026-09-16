"""
download_musetalk.py — Fetch MuseTalk 1.5 weights into models/musetalk.

Run from setup_musetalk.bat. Overlay .venv is not used.
"""

import os
import urllib.request

from huggingface_hub import hf_hub_download, snapshot_download

from identity import (
    HF_HOME,
    MUSETALK_DIR,
    MUSETALK_VENDOR,
    ensure_identity_dirs,
)

S3FD_URLS = (
    "https://huggingface.co/camenduru/face-alignment/resolve/main/s3fd-619a316812.pth",
    "https://www.adrianbulat.com/downloads/python-fan/s3fd-619a316812.pth",
)


def main():
    ensure_identity_dirs()
    os.environ["HF_HOME"] = HF_HOME
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    os.makedirs(MUSETALK_DIR, exist_ok=True)
    print("Downloading MuseTalk 1.5 UNet...")
    snapshot_download(
        "TMElyralab/MuseTalk",
        local_dir=MUSETALK_DIR,
        allow_patterns=["musetalkV15/*"],
    )
    print("Downloading SD VAE...")
    snapshot_download(
        "stabilityai/sd-vae-ft-mse",
        local_dir=os.path.join(MUSETALK_DIR, "sd-vae"),
        allow_patterns=["config.json", "diffusion_pytorch_model.safetensors"],
        ignore_patterns=["*.msgpack", "*.h5", "*.bin"],
    )
    print("Downloading whisper-tiny...")
    snapshot_download(
        "openai/whisper-tiny",
        local_dir=os.path.join(MUSETALK_DIR, "whisper"),
        ignore_patterns=["*.msgpack", "*.h5", "flax_model*", "*.bin"],
    )
    print("Downloading DWPose ONNX...")
    os.makedirs(os.path.join(MUSETALK_DIR, "dwpose"), exist_ok=True)
    hf_hub_download(
        "yzd-v/DWPose",
        "dw-ll_ucoco_384.onnx",
        local_dir=os.path.join(MUSETALK_DIR, "dwpose"),
    )
    print("Downloading face-parse-bisent...")
    snapshot_download(
        "ManyOtherFunctions/face-parse-bisent",
        local_dir=os.path.join(MUSETALK_DIR, "face-parse-bisent"),
        allow_patterns=["79999_iter.pth", "resnet18-5c106cde.pth"],
    )
    _download_s3fd()
    _patch_sfd_torch_import()
    print("MuseTalk weights ready under models/musetalk")


def _download_s3fd():
    dest = os.path.join(
        MUSETALK_VENDOR,
        "musetalk",
        "utils",
        "face_detection",
        "detection",
        "sfd",
        "s3fd.pth",
    )
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.isfile(dest) and os.path.getsize(dest) > 1_000_000:
        return
    last_error = None
    for url in S3FD_URLS:
        try:
            print("Downloading S3FD from", url)
            urllib.request.urlretrieve(url, dest)
            if os.path.getsize(dest) > 1_000_000:
                return
        except Exception as exc:
            last_error = exc
    raise RuntimeError("S3FD download failed: {}".format(last_error))


def _patch_sfd_torch_import():
    path = os.path.join(
        MUSETALK_VENDOR,
        "musetalk",
        "utils",
        "face_detection",
        "detection",
        "sfd",
        "sfd_detector.py",
    )
    if not os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    if "import torch\n" in text:
        return
    text = text.replace("import os\n", "import os\nimport torch\n", 1)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


if __name__ == "__main__":
    main()
