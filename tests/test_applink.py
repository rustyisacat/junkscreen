import json, os, socket, ssl, struct, tempfile, threading, time, unittest
from pathlib import Path

from junk import applink, firewall, h264, pairing


class Recorder:
    """A fake wf-recorder: a real pipe the test writes into."""
    def __init__(self):
        r, self.w = os.pipe()
        self.stdout, self.stopped = os.fdopen(r, "rb", 0), False

    def terminate(self):
        self.stopped = True
        try:
            os.close(self.w)
        except OSError:
            pass

    def wait(self, timeout=None):
        return 0


def message(kind, payload):
    return struct.pack(">BI", kind, len(payload)) + payload


def read(sock):
    def exactly(n):
        data = b""
        while len(data) < n:
            part = sock.recv(n - len(data))
            if not part:
                raise EOFError
            data += part
        return data
    kind, size = struct.unpack(">BI", exactly(5))
    return kind, exactly(size)


class ChunkTest(unittest.TestCase):
    def test_joins_quick_pieces_and_splits_on_a_pause(self):
        r, w = os.pipe()

        def write():
            os.write(w, b"aa"); os.write(w, b"bb"); time.sleep(0.1); os.write(w, b"cc"); os.close(w)

        threading.Thread(target=write).start()
        self.assertEqual(list(h264.chunks(r, quiet=0.02)), [b"aabb", b"cc"])
        os.close(r)


class LinkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.dir.name)
        cls.cert = pairing.certificate(cls.folder)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def setUp(self):
        self.recorders, self.touches, self.releases = [], [], []

        def record():
            self.recorders.append(Recorder())
            return self.recorders[-1]

        self.server = applink.serve(pairing.Pairing(self.folder, "123456"), self.touches.append, record,
                                    "127.0.0.1", 0, self.cert, size=(1280, 720),
                                    release=lambda: self.releases.append(1), limit=3, patience=1)
        self.addCleanup(self.server.shutdown)

    def connect(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        sock = context.wrap_socket(socket.create_connection(self.server.server_address, timeout=4))
        self.addCleanup(sock.close)
        return sock

    def wait_for(self, true):
        for _ in range(200):
            if true():
                return
            time.sleep(0.02)
        self.fail("timed out")

    def hello(self, sock, **content):
        sock.sendall(message(1, json.dumps(content or {"code": "123456"}).encode()))
        return read(sock)

    def test_pair_then_video_then_touch_then_goodbye(self):
        s = self.connect()
        kind, body = self.hello(s)
        self.assertEqual(kind, 1)
        ok = json.loads(body)
        self.assertEqual((ok["width"], ok["height"]), (1280, 720))
        self.assertTrue(ok["token"])
        self.wait_for(lambda: self.recorders)
        os.write(self.recorders[0].w, b"frame1")
        self.assertEqual(read(s), (2, b"frame1"))
        s.sendall(message(2, b'{"t":"down","x":0.5,"y":0.5}'))
        self.wait_for(lambda: self.touches)
        self.assertEqual(self.touches[0]["t"], "down")
        s.close()
        self.wait_for(lambda: self.recorders[0].stopped and self.releases)

    def test_refused_without_video(self):
        for first in (message(1, b'{"code":"000000"}'), message(2, b"{}"), message(1, b"[1]"), message(1, b"nope"),
                      struct.pack(">BI", 1, 5000), b"\x01\x00"):
            s = self.connect()
            s.sendall(first)
            if len(first) < 5:
                s.close()
                continue
            try:
                kind = read(s)[0]
                self.assertEqual(kind, 3, first)
                read(s)
                self.fail("connection stayed open")
            except (EOFError, ConnectionError, ssl.SSLError):
                pass
        self.assertEqual(self.recorders, [])

    def test_viewer_that_stops_reading_is_dropped(self):
        s = self.connect()
        self.hello(s)
        self.wait_for(lambda: self.recorders)

        def flood():
            try:
                while True:
                    os.write(self.recorders[0].w, b"x" * 65536)
                    time.sleep(0.005)
            except OSError:
                pass

        threading.Thread(target=flood, daemon=True).start()
        self.wait_for(lambda: self.recorders[0].stopped)

    def test_backlog_restarts_the_connection_instead_of_adding_delay(self):
        s = self.connect()
        self.hello(s)
        self.wait_for(lambda: self.recorders)
        self.server.patience = 30  # so only the backlog can end it

        def flood():
            try:
                while True:
                    os.write(self.recorders[0].w, b"x" * 32768)
                    time.sleep(0.004)
            except OSError:
                pass

        threading.Thread(target=flood, daemon=True).start()
        self.wait_for(lambda: self.recorders[0].stopped)

    def test_shutdown_stops_recorders(self):
        s = self.connect()
        self.hello(s)
        self.wait_for(lambda: self.recorders)
        self.server.shutdown()
        self.assertTrue(self.recorders[0].stopped)


class PortsTest(unittest.TestCase):
    def test_every_port_is_listed(self):
        for running in ("ufw", "firewalld", None):
            text = firewall.help_text("10.0.0.0/24", [8730, 8731], active=lambda n: n == running)
            self.assertIn("8730", text, running)
            self.assertIn("8731", text, running)


if __name__ == "__main__":
    unittest.main()
