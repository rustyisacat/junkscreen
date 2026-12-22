import http.client, io, socket, threading, time, unittest

from junk import network, pointer, server, video
from tests.test_server import FakeSource
from tests.test_video import FakeProc


def link(name, address, prefix=24):
    return {"ifname": name, "addr_info": [{"local": address, "prefixlen": prefix}]}


class ServerCase(unittest.TestCase):
    def serve(self, **kw):
        self.httpd = server.make("s3cret", print, FakeSource(), host="127.0.0.1", port=0, **kw)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=3)
        self.addCleanup(conn.close)
        conn.request("GET", path)
        reply = conn.getresponse()
        return reply.status, reply.getheader("Location"), reply.read()


class PairingTest(ServerCase):
    def test_typed_code_leads_to_the_screen(self):
        self.serve(code="123456")
        status, _, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"<form", body)
        self.assertNotIn(b"s3cret", body)
        for typed in ("123456", "123+456"):
            self.assertEqual(self.get("/?c=" + typed)[:2], (303, "/?k=s3cret"))

    def test_five_wrong_codes_turn_typing_off(self):
        self.serve(code="123456")
        for _ in range(5):
            self.assertIsNone(self.get("/?c=000000")[1])
        status, location, body = self.get("/?c=123456")
        self.assertIsNone(location)
        self.assertIn(b"Restart junkscreen", body)
        self.assertEqual(self.get("/?k=s3cret")[0], 200)  # the QR link still works

    def test_no_code_means_no_pairing(self):
        self.serve()
        self.assertIsNone(self.get("/?c=")[1])

    def test_garbage_request_is_refused_quietly(self):
        self.serve(code="123456")
        with socket.create_connection(("127.0.0.1", self.httpd.server_address[1]), timeout=3) as s:
            s.sendall(b"GET http://[ HTTP/1.1\r\n\r\n")
            self.assertIn(b" 403 ", s.recv(100))

    def test_connections_are_limited(self):
        self.serve(limit=2)
        address = ("127.0.0.1", self.httpd.server_address[1])
        idle = [socket.create_connection(address, timeout=3) for _ in range(2)]
        for s in idle:
            self.addCleanup(s.close)
        time.sleep(0.2)
        with socket.create_connection(address, timeout=3) as extra:
            self.assertEqual(extra.recv(1), b"")  # closed at once


class NetworkTest(unittest.TestCase):
    def test_prefers_the_home_network_over_a_vpn(self):
        links = [link("lo", "127.0.0.1", 8), link("tailscale0", "100.1.2.3", 32),
                 link("tun0", "10.8.0.2"), link("docker0", "172.17.0.1", 16),
                 link("wlan0", "192.168.5.7")]
        self.assertEqual(network.pick(links, route="10.8.0.2"), ("192.168.5.7", "192.168.5.0/24"))

    def test_works_without_an_internet_route(self):
        self.assertEqual(network.pick([link("eth0", "10.0.0.5")], route=None), ("10.0.0.5", "10.0.0.0/24"))

    def test_keeps_the_routed_card_when_there_are_two(self):
        links = [link("eth0", "10.0.0.5"), link("wlan0", "192.168.5.7")]
        self.assertEqual(network.pick(links, route="192.168.5.7")[0], "192.168.5.7")

    def test_nothing_usable(self):
        self.assertIsNone(network.pick([link("lo", "127.0.0.1", 8)], route=None))


class ErrorTest(unittest.TestCase):
    def test_a_broken_recorder_says_why(self):
        said = []

        def start():
            proc = FakeProc(b"", dies=True)
            proc.log = io.BytesIO(b"setting up\nno such encoder\n")
            proc.wait = lambda timeout=None: 255  # a real crash does not exit cleanly
            return proc

        source = video.Source(start, report=said.append)
        with source.viewer():
            self.assertIsNone(source.next(0, timeout=1.2))
        self.assertEqual(len(said), 1)  # once, not on every retry
        self.assertIn("no such encoder", said[0])

    def test_absurd_coordinates_are_ignored(self):
        pointer.Touch(None).handle({"t": "down", "x": 10 ** 400, "y": 0})


if __name__ == "__main__":
    unittest.main()
