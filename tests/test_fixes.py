import http.client, threading, unittest

from junk import firewall, monitor, pointer, server
from tests.test_server import PIC, FakeSource

PIC2 = b"\xff\xd8y\xff\xd9"


class Stalls(FakeSource):
    """One picture, a quiet spell, another picture, then the viewer leaves."""
    def __init__(self):
        self.replies = [(1, PIC), None, (2, PIC2)]

    def next(self, after, timeout):
        if not self.replies:
            raise BrokenPipeError
        return self.replies.pop(0)


class FreezeTest(unittest.TestCase):
    def get(self, source, path):
        httpd = server.make("k", print, source, host="127.0.0.1", port=0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        conn = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=3)
        self.addCleanup(conn.close)
        conn.request("GET", path)
        reply = conn.getresponse()
        return reply.status, reply.read()

    def test_a_quiet_spell_does_not_end_the_stream(self):
        body = self.get(Stalls(), "/stream?k=k")[1]
        self.assertEqual(body.count(PIC), 2)  # sent again to keep the line alive
        self.assertIn(PIC2, body)

    def test_page_can_tell_the_server_is_there(self):
        self.assertEqual(self.get(FakeSource(), "/ping?k=k")[0], 204)
        self.assertEqual(self.get(FakeSource(), "/ping")[0], 403)
        self.assertIn("/ping", server.PAGE.read_text())


class CleanupTest(unittest.TestCase):
    def test_every_step_runs_even_if_one_fails(self):
        ran = []

        def broken():
            raise OSError("socket gone")

        monitor.cleanup([broken, lambda: ran.append("monitor")])
        self.assertEqual(ran, ["monitor"])

    def test_failed_release_is_tried_again(self):
        class Flaky:
            fails, ups = 1, 0

            def move(self, x, y): pass
            def down(self): pass

            def up(self):
                if self.fails:
                    self.fails -= 1
                    raise OSError
                self.ups += 1

        p = Flaky()
        touch = pointer.Touch(p)
        touch.handle({"t": "down", "x": 0, "y": 0})
        with self.assertRaises(OSError):
            touch.release()
        touch.release()
        self.assertEqual(p.ups, 1)


class FirewallTest(unittest.TestCase):
    def help(self, running):
        return firewall.help_text("10.0.0.0/24", [8730], active=lambda name: name == running)

    def test_each_firewall_gets_its_own_command(self):
        self.assertIn("sudo ufw allow from 10.0.0.0/24 to any port 8730 proto tcp", self.help("ufw"))
        text = self.help("firewalld")
        self.assertIn("sudo firewall-cmd", text)
        self.assertIn("10.0.0.0/24", text)
        self.assertIn("8730", text)

    def test_unknown_firewall_still_says_what_to_open(self):
        text = self.help(None)
        self.assertIn("TCP port 8730", text)
        self.assertIn("10.0.0.0/24", text)


if __name__ == "__main__":
    unittest.main()
