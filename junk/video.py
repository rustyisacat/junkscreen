"""Runs wf-recorder on the extra monitor and hands each viewer the newest JPEG."""
import contextlib
import subprocess
import tempfile
import threading
import time

from .monitor import NAME

def command(output):
    return ["wf-recorder", "-y", "-o", output, "-c", "mjpeg", "-x", "yuvj420p", "-D", "-r", "30",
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


def record(output=NAME):
    log = tempfile.TemporaryFile()
    proc = subprocess.Popen(command(output), stdout=subprocess.PIPE, stderr=log, bufsize=0)
    proc.log = log
    return proc


class Source:
    def __init__(self, start=record, report=print):
        self._start, self._proc, self._viewers = start, None, 0
        self._report, self._said = report, None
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
        failed = proc.wait() != 0  # 0 means it was asked to stop, as when the monitor moves
        with self._new:
            if self._proc is proc:  # it died on its own
                self._proc = None
                if failed:
                    self._explain(getattr(proc, "log", None))

    def _explain(self, log):
        if not log:
            return
        log.seek(0)
        lines = log.read().decode(errors="replace").strip().splitlines()[-4:]
        message = "junkscreen: the screen recorder stopped:\n  " + "\n  ".join(lines or ["(it printed nothing)"])
        if message != self._said:
            self._said = message
            self._report(message)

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
