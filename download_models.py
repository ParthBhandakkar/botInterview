"""
download_models.py — Pull dots.tts-mf weights into models/ with curl (skip Hugging Face Xet).
"""

import os
import subprocess
import sys

from identity import DOTS_DIR, dots_local_dir, ensure_identity_dirs

DOTS_BASE = "https://huggingface.co/dots-studio/dots.tts-mf/resolve/main/"
DOTS_FILES = (
    ("config.json", 2091),
    ("llm_config.json", 2727),
    ("tokenizer_config.json", 5886),
    ("added_tokens.json", 831),
    ("special_tokens_map.json", 1398),
    ("chat_template.jinja", 2427),
    ("latent_stats.pt", 3197),
    ("merges.txt", 1671853),
    ("vocab.json", 2776833),
    ("tokenizer.json", 11423263),
    ("speaker_encoder.safetensors", 29150484),
    ("vocoder.safetensors", 723585584),
    ("model.safetensors", 4398915254),
)


def _download(dest_dir, base, name, expected):
    dest = os.path.join(dest_dir, name)
    if os.path.isfile(dest) and os.path.getsize(dest) == expected:
        print("already have", name)
        return
    url = base + name
    print("downloading", name)
    completed = subprocess.run(
        [
            "curl.exe",
            "-L",
            "--fail",
            "--retry",
            "8",
            "--retry-all-errors",
            "-C",
            "-",
            "-o",
            dest,
            url,
        ],
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("curl failed for {} ({})".format(name, completed.returncode))
    size = os.path.getsize(dest)
    if size != expected:
        raise RuntimeError("{} size {} != expected {}".format(name, size, expected))


def main():
    ensure_identity_dirs()
    print("dots.tts-mf (~5 GB)")
    for name, expected in DOTS_FILES:
        _download(DOTS_DIR, DOTS_BASE, name, expected)
    if not dots_local_dir():
        print("dots.tts-mf files missing after download", file=sys.stderr)
        sys.exit(1)
    print("dots.tts-mf at", dots_local_dir())


if __name__ == "__main__":
    main()
