import io, os, queue, threading, unittest

from junk import applink, video


class Proc:
    def __init__(self, code):
        self.returncode, self.stdout, self.log = code, io.BytesIO(), io.BytesIO(b"a harmless warning")

    def wait(self, timeout=None):
        return self.returncode


def browser_says(code):
    said, proc = [], Proc(code)
    source = video.Source(report=said.append)
    source._proc = proc
    source._read(proc)
    return said


def app_says(code):
    said, proc = [], Proc(code)
    read, write = os.pipe()
    os.close(write)
    server = applink.Server.__new__(applink.Server)
    server.live, server.lock, server.said, server.report = {proc}, threading.Lock(), None, said.append
    with os.fdopen(read, "rb") as proc.stdout:
        server._collect(proc, queue.Queue(), threading.Event())
    return said


class QuietStopTest(unittest.TestCase):
    def test_a_recorder_that_was_asked_to_stop_is_not_reported(self):  # moving the monitor does this
        self.assertEqual((browser_says(0), app_says(0)), ([], []))

    def test_a_recorder_that_failed_is_still_reported(self):
        for said in (browser_says(1), app_says(1)):
            self.assertIn("a harmless warning", said[0])
