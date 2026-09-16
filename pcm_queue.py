"""Queue-backed PCM reader so WASAPI loopback never blocks the listen thread."""

import audioop
import queue
import time


def drain_pcm(chunks, leftover, nbytes, wait_s=0.08):
    """Pull bytes from a queue, padding with zeros if the producer is silent."""
    buf = leftover or b""
    deadline = time.time() + max(0.0, wait_s)
    while len(buf) < nbytes and time.time() < deadline:
        remaining = deadline - time.time()
        if remaining <= 0:
            break
        try:
            buf += chunks.get(timeout=remaining)
        except queue.Empty:
            break
    if len(buf) < nbytes:
        buf += b"\x00" * (nbytes - len(buf))
    return buf[:nbytes], buf[nbytes:]


class QueuedMonoReader:
    """SpeechRecognition-style stream.read(frames) from a byte queue."""

    def __init__(self, chunks, channels, chunk_frames):
        self._chunks = chunks
        self._channels = max(1, int(channels or 1))
        self._chunk_frames = int(chunk_frames or 1024)
        self._leftover = b""

    def read(self, size):
        frames = int(size or self._chunk_frames)
        need = frames * 2 * self._channels
        data, self._leftover = drain_pcm(self._chunks, self._leftover, need)
        if self._channels > 1:
            data = audioop.tomono(data, 2, 0.5, 0.5)
        return data

    def is_stopped(self):
        return False

    def stop_stream(self):
        return None

    def close(self):
        return None
