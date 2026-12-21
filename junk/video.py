"""Runs wf-recorder on the extra monitor and hands each viewer the newest JPEG."""
import contextlib
import subprocess
import threading
import time

from .monitor import NAME

COMMAND = ["wf-recorder", "-y", "-o", NAME, "-c", "mjpeg", "-x", "yuvj420p", "-D", "-r", "30",
           "-p", "qmin=4", "-p", "qmax=6", "-m", "mjpeg", "-f", "/dev/stdout"]


def frames(stream):
    """Cut a run of JPEGs apart. FF D9 cannot occur inside picture data, so it marks the end."""
    buf = bytearray()
    while chunk := stream.read(65536):
        buf += chunk
        while True:
            start = buf.find(b"\xff\xd8")
            end = buf.find(b"\xff\xd9", start + 2) if start >= 0 else -1
            if end < 0:
                break
            yield bytes(buf[start:end + 2])
            del buf[:end + 2]


def record():
    return subprocess.Popen(COMMAND, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)


class Source:
    def __init__(self, start=record):
        self._start, self._proc, self._viewers = start, None, 0
        self._latest = (0, b"")
        self._new = threading.Condition()

    @contextlib.contextmanager
    def viewer(self):
        with self._new:
            self._viewers += 1
            if self._proc is None:
                self._run()
        try:
            yield
        finally:
            with self._new:
                self._viewers -= 1
                if not self._viewers:
                    self._stop()

    def _run(self):
        self._proc = self._start()
        threading.Thread(target=self._read, args=(self._proc,), daemon=True).start()

    def _read(self, proc):
        for frame in frames(proc.stdout):
            with self._new:
                self._latest = (self._latest[0] + 1, frame)
                self._new.notify_all()
        proc.wait()
        with self._new:
            if self._proc is proc:  # it died on its own
                self._proc = None

    def next(self, after, timeout):
        """The newest (number, jpeg) later than `after`, or None."""
        deadline = time.monotonic() + timeout
        with self._new:
            while self._latest[0] <= after:
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                if not self._new.wait(min(left, 0.5)) and self._proc is None and self._viewers:
                    self._run()
            return self._latest

    def _stop(self):
        proc, self._proc = self._proc, None
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def close(self):
        with self._new:
            self._stop()
