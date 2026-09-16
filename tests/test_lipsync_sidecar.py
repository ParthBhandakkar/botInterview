"""Overlay MuseTalk JSON handshake must ignore vendor stdout prints."""

import json
import unittest

from lipsync_sidecar import read_sidecar_json


class ReadSidecarJsonTests(unittest.TestCase):
    def test_skips_facealignment_cuda_start(self):
        lines = iter(["cuda start\n", json.dumps({"ready": True, "engine": "musetalk-1.5"}) + "\n"])
        skipped = []
        payload = read_sidecar_json(lambda: next(lines, ""), on_skip=skipped.append)
        self.assertEqual(skipped, ["cuda start"])
        self.assertTrue(payload["ready"])
        self.assertEqual(payload["engine"], "musetalk-1.5")

    def test_empty_stdout_returns_none(self):
        self.assertIsNone(read_sidecar_json(lambda: ""))

    def test_skips_blank_then_reads_ok(self):
        lines = iter(["\n", "  \n", '{"ok": true, "n": 12}\n'])
        payload = read_sidecar_json(lambda: next(lines, ""))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["n"], 12)


if __name__ == "__main__":
    unittest.main()
