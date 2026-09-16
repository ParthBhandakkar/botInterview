"""
avatar_sidecar.py — MuseTalk 1.5 worker in .venv-musetalk (not overlay, not dots).

stdin: one JSON line {"wav": path, "out": dir}
stdout: JSONL {"ready": true} then {"ok": true, "n": N, "fps": 20}
"""

import json
import os
import sys
import traceback

from identity import ensure_identity_dirs, musetalk_vendor_dir, musetalk_weights_dir


def _emit(payload):
    sys.__stdout__.write(json.dumps(payload) + "\n")
    sys.__stdout__.flush()


def _worker():
    ensure_identity_dirs()
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    if not musetalk_vendor_dir() or not musetalk_weights_dir():
        _emit({"ready": False, "error": "MuseTalk vendor or models/musetalk missing"})
        return
    real_out = sys.stdout
    sys.stdout = sys.stderr
    try:
        from musetalk_runtime import MuseTalkSession

        session = MuseTalkSession()
    except Exception as exc:
        sys.stdout = real_out
        _emit({"ready": False, "error": str(exc)})
        traceback.print_exc(file=sys.stderr)
        return
    sys.stdout = real_out
    _emit({"ready": True, "engine": "musetalk-1.5"})
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
            wav = request.get("wav")
            out = request.get("out")
            if not wav or not out:
                raise ValueError("wav and out are required")
            if not os.path.isfile(wav):
                raise ValueError("missing wav: {}".format(wav))
            sys.stdout = sys.stderr
            try:
                count, fps = session.infer_to_dir(wav, out)
            finally:
                sys.stdout = real_out
            _emit({"ok": True, "n": count, "fps": fps, "out": out})
        except Exception as exc:
            sys.stdout = real_out
            _emit({"ok": False, "error": str(exc)})
            traceback.print_exc(file=sys.stderr)


if __name__ == "__main__":
    _worker()
