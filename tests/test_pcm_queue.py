"""Unit tests for queued PCM reads (no audio hardware)."""

import queue
import unittest

from pcm_queue import QueuedMonoReader, drain_pcm


class DrainPcmTests(unittest.TestCase):
    def test_pads_zeros_when_queue_is_empty(self):
        data, leftover = drain_pcm(queue.Queue(), b"", 8, wait_s=0.01)
        self.assertEqual(data, b"\x00" * 8)
        self.assertEqual(leftover, b"")

    def test_returns_queued_bytes_without_padding(self):
        chunks = queue.Queue()
        chunks.put(b"abcdefgh")
        data, leftover = drain_pcm(chunks, b"", 8, wait_s=0.01)
        self.assertEqual(data, b"abcdefgh")
        self.assertEqual(leftover, b"")

    def test_keeps_leftover_bytes(self):
        chunks = queue.Queue()
        chunks.put(b"abcdef")
        data, leftover = drain_pcm(chunks, b"", 4, wait_s=0.01)
        self.assertEqual(data, b"abcd")
        self.assertEqual(leftover, b"ef")


class QueuedMonoReaderTests(unittest.TestCase):
    def test_read_does_not_block_on_silence(self):
        reader = QueuedMonoReader(queue.Queue(), channels=1, chunk_frames=4)
        pcm = reader.read(4)
        self.assertEqual(len(pcm), 8)

    def test_stereo_is_folded_to_mono(self):
        chunks = queue.Queue()
        # two stereo frames: (1,0) then (1,0) as int16 little-endian
        chunks.put(b"\x01\x00\x00\x00\x01\x00\x00\x00")
        reader = QueuedMonoReader(chunks, channels=2, chunk_frames=2)
        pcm = reader.read(2)
        self.assertEqual(len(pcm), 4)
