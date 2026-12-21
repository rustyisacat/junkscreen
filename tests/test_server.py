import contextlib, http.client, json, threading, unittest
from unittest import mock
from junk import server

PIC = b"\xff\xd8x\xff\xd9"


class FakeSource:
    sent = False

    @contextlib.contextmanager
    def viewer(self):
        yield

    def next(self, after, timeout):
        if after:
            raise BrokenPipeError
        return 1, PIC


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.touches = []
        self.httpd = server.make("s3cret", self.touches.append, FakeSource(), host="127.0.0.1", port=0)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def ask(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=3)
        self.addCleanup(conn.close)
        conn.request(method, path, body)
        reply = conn.getresponse()
        return reply.status, reply.read()

    def test_every_route_needs_the_key(self):
        for method, path in (("GET", "/"), ("GET", "/stream"), ("POST", "/touch"), ("GET", "/?k=wrong"),
                             ("GET", "/?k=%C3%A9")):
            self.assertEqual(self.ask(method, path)[0], 403, path)
        self.assertEqual(self.touches, [])

    def test_page_and_unknown_path(self):
        status, body = self.ask("GET", "/?k=s3cret")
        self.assertEqual(status, 200)
        self.assertIn(b"<img", body)
        self.assertEqual(self.ask("GET", "/api/streams?k=s3cret")[0], 404)

    def test_stream_sends_the_picture(self):
        body = self.ask("GET", "/stream?k=s3cret")[1]
        self.assertIn(b"Content-Length: %d" % len(PIC), body)
        self.assertIn(PIC, body)

    def test_touch(self):
        msg = {"t": "down", "x": 0.5, "y": 0.5}
        self.assertEqual(self.ask("POST", "/touch?k=s3cret", json.dumps(msg))[0], 204)
        self.assertEqual(self.touches, [msg])
        for bad in ("nope", "[1]"):
            self.assertEqual(self.ask("POST", "/touch?k=s3cret", bad)[0], 400)
        self.assertEqual(self.ask("POST", "/touch?k=s3cret", "x" * 70000)[0], 413)

    def test_starting_does_not_wait_on_name_lookup(self):
        with mock.patch("socket.getfqdn", side_effect=AssertionError("looked up a name")):
            server.make("k", print, FakeSource(), host="127.0.0.1", port=0).server_close()


if __name__ == "__main__":
    unittest.main()
