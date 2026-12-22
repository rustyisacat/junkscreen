import io, json, os, socket, ssl, struct, threading, time, unittest

from junk import applink, network, pairing, server
from tests.test_applink import LinkTest, message, read
from tests.test_server import FakeSource


class PortTest(LinkTest):
    def raw(self):
        s = socket.create_connection(self.server.server_address, timeout=4)
        self.addCleanup(s.close)
        return s

    def test_a_slow_hello_is_cut_off(self):
        self.server.hello_time = 0.5
        s = self.connect()
        s.sendall(b"\x01")
        start = time.monotonic()
        try:
            for byte in struct.pack(">I", 100) + b"x" * 20:
                time.sleep(0.2)
                s.sendall(bytes([byte]))
                if time.monotonic() - start > 2:
                    self.fail("still open")
        except OSError:
            pass

    def test_silent_connections_do_not_lock_out_the_tablet(self):
        for _ in range(12):
            self.raw()
        time.sleep(0.3)
        self.assertEqual(self.hello(self.connect())[0], 1)

    def test_touches_arrive_while_video_is_backed_up(self):
        s = self.connect()
        self.hello(s)
        self.wait_for(lambda: self.recorders)
        self.server.patience = 10

        def flood():
            try:
                for _ in range(20):
                    os.write(self.recorders[0].w, b"x" * 65536)
                    time.sleep(0.005)
            except OSError:
                pass

        threading.Thread(target=flood, daemon=True).start()
        time.sleep(0.4)  # nobody is reading video
        for _ in range(20):
            s.sendall(message(2, b'{"t":"move","x":0,"y":0}'))
        self.wait_for(lambda: len(self.touches) == 20)

    def test_a_dead_recorder_is_explained(self):
        said = []
        self.server.report = said.append
        s = self.connect()
        self.hello(s)
        self.wait_for(lambda: self.recorders)
        self.recorders[0].log = io.BytesIO(b"no VA-API here\n")
        self.recorders[0].wait = lambda timeout=None: 255  # a real crash does not exit cleanly
        os.close(self.recorders[0].w)
        self.wait_for(lambda: said)
        self.assertIn("no VA-API here", said[0])


class NoRecorderTest(unittest.TestCase):
    def test_a_recorder_that_cannot_start_is_explained(self):
        import tempfile
        from pathlib import Path
        said = []
        with tempfile.TemporaryDirectory() as d:
            paired = pairing.Pairing(Path(d), "123456")

            def record():
                raise OSError("the virtual monitor is gone")

            link = applink.serve(paired, print, record, "127.0.0.1", 0, pairing.certificate(Path(d)), size=(8, 8),
                                 release=lambda: None, report=said.append)
            self.addCleanup(link.shutdown)
            ctx = ssl._create_unverified_context()
            with ctx.wrap_socket(socket.create_connection(link.server_address, timeout=4)) as s:
                s.sendall(message(1, b'{"code": "123456"}'))
                while s.recv(4096):
                    pass
            deadline = time.monotonic() + 3
            while not said and time.monotonic() < deadline:
                time.sleep(0.05)
        self.assertIn("the virtual monitor is gone", said[0])


class TypedCodeTest(unittest.TestCase):
    def test_typing_in_a_browser_closes_app_pairing(self):
        used = []
        httpd = server.make("k", print, FakeSource(), host="127.0.0.1", port=0, code="123456",
                            on_typed=lambda: used.append(1))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        import http.client
        for typed, expected in (("000000", 0), ("123456", 1)):
            c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=3)
            c.request("GET", "/?c=" + typed)
            c.getresponse().read()
            c.close()
            self.assertEqual(len(used), expected)

    def test_closed_pairing_keeps_paired_devices(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            p = pairing.Pairing(Path(d), "123456")
            token = p.check({"code": "123456"})[1]
            p.stop_pairing()
            self.assertFalse(p.check({"code": "123456"})[0])
            self.assertTrue(p.check({"token": token})[0])


class UsbTest(unittest.TestCase):
    def test_app_addresses(self):
        self.assertEqual(network.app_hosts("192.168.1.5", usb=False), ["192.168.1.5"])
        self.assertEqual(network.app_hosts("192.168.1.5", usb=True), ["192.168.1.5", "127.0.0.1"])
        self.assertEqual(network.app_hosts("127.0.0.1", usb=True), ["127.0.0.1"])
        self.assertEqual(network.app_hosts("0.0.0.0", usb=True), ["0.0.0.0"])


del LinkTest  # run its cases once, in test_applink
if __name__ == "__main__":
    unittest.main()
