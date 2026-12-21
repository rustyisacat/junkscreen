import io, threading, time, unittest
from junk import video

A = b"\xff\xd8aaa\xff\x00\xff\xd9"
B = b"\xff\xd8bb\xff\xd9"


class Drip(io.RawIOBase):
    """Hands out a few bytes at a time, like a pipe."""
    def __init__(self, data):
        self.data = data

    def read(self, n=-1):
        out, self.data = self.data[:3], self.data[3:]
        return out


class Running(Drip):
    """Stays open after its data, like a recorder that has not exited."""
    def __init__(self, data):
        super().__init__(data)
        self.closed_by_us = threading.Event()

    def read(self, n=-1):
        return super().read(n) or (self.closed_by_us.wait(5) and b"")


class FakeProc:
    def __init__(self, data, dies=False):
        self.stdout, self.stopped = Drip(data) if dies else Running(data), False

    def terminate(self):
        self.stopped = True
        if isinstance(self.stdout, Running):
            self.stdout.closed_by_us.set()

    def wait(self, timeout=None):
        return 0


class VideoTest(unittest.TestCase):
    def test_splits_pictures_across_reads(self):
        self.assertEqual(list(video.frames(Drip(b"junk" + A + B + b"\xff\xd8half"))), [A, B])

    def test_recorder_starts_for_first_viewer_and_stops_after_last(self):
        procs = []
        source = video.Source(lambda: procs.append(FakeProc(A)) or procs[-1])
        self.assertEqual(procs, [])
        with source.viewer():
            with source.viewer():
                self.assertEqual(source.next(0, timeout=2)[1], A)
            self.assertFalse(procs[0].stopped)
        self.assertTrue(procs[0].stopped)
        self.assertEqual(len(procs), 1)

    def test_slow_viewer_gets_only_the_newest_picture(self):
        source = video.Source(lambda: FakeProc(A + B))
        with source.viewer():
            time.sleep(0.2)
            self.assertEqual(source.next(0, timeout=1), (2, B))
            self.assertIsNone(source.next(2, timeout=0.1))

    def test_recorder_that_dies_is_started_again(self):
        data = [A, B]
        source = video.Source(lambda: FakeProc(data.pop(0), dies=True) if len(data) > 1 else FakeProc(data[0]))
        with source.viewer():
            self.assertEqual(source.next(0, timeout=2)[1], A)
            self.assertEqual(source.next(1, timeout=3)[1], B)


if __name__ == "__main__":
    unittest.main()
