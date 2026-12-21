"""The app's video: raw H.264 from wf-recorder, cut where the recorder pauses."""
import os
import select
import subprocess
import tempfile

from . import windows
from .monitor import NAME

def command(output):
    return ["wf-recorder", "-y", "-o", output, "-c", "h264_vaapi", "-d", "/dev/dri/renderD128", "-D", "-r", "60",
           "-b", "0", "-p", "g=60", "-p", "b=16000000", "-m", "h264", "-f", "/dev/stdout"]


def record(output=NAME):
    log = tempfile.TemporaryFile()
    proc = subprocess.Popen(command(output), stdout=subprocess.PIPE, stderr=log, bufsize=0)
    proc.log = log
    return proc


def _ready(fd, quiet):
    if os.name == "nt":
        return windows.pipe_ready(fd, quiet)
    return bool(select.select([fd], [], [], quiet)[0])


def chunks(fd, quiet=0.002, most=1 << 20, ready=_ready):
    """Everything written in one burst is one frame, so send it as soon as the pipe goes quiet."""
    pending = bytearray()
    while part := os.read(fd, most):
        pending += part
        if len(pending) < most and ready(fd, quiet):
            continue
        yield bytes(pending)
        pending.clear()
    if pending:
        yield bytes(pending)
