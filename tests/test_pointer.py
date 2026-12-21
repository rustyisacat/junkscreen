import struct, unittest
from junk import pointer


class FakePointer:
    def __init__(self):
        self.log = []

    def move(self, x, y):
        self.log.append(("move", x, y))

    def down(self):
        self.log.append("down")

    def up(self):
        self.log.append("up")


class TouchTest(unittest.TestCase):
    def setUp(self):
        self.now, self.p = 0.0, FakePointer()
        self.touch = pointer.Touch(self.p, clock=lambda: self.now)

    def send(self, t, x=0.5, y=0.25):
        self.touch.handle({"t": t, "x": x, "y": y})

    def test_down_moves_then_presses_and_up_releases(self):
        self.send("down")
        self.send("up", 1, 1)
        self.assertEqual(self.p.log, [("move", 0.5, 0.25), "down", ("move", 1, 1), "up"])

    def test_bad_messages_are_ignored(self):
        for x in (-0.1, 1.1, "0.5", None, True, float("nan")):
            self.send("down", x)
        self.touch.handle({"t": "down"})
        self.send("jump")
        self.send("up")
        self.send("move")
        self.assertEqual(self.p.log, [])

    def test_silent_device_releases_the_button(self):
        self.send("down")
        self.now = 1.0
        self.send("move")
        self.now = 2.4
        self.touch.tick()
        self.assertNotIn("up", self.p.log)
        self.now = 2.6
        self.touch.tick()
        self.touch.tick()
        self.assertEqual(self.p.log.count("up"), 1)

    def test_release(self):
        self.send("down")
        self.touch.release()
        self.assertEqual(self.p.log[-1], "up")


class WireTest(unittest.TestCase):
    def test_message_layout(self):
        self.assertEqual(pointer.message(3, 2, b"ab"), struct.pack("=II", 3, (10 << 16) | 2) + b"ab")

    def test_string_is_padded(self):
        self.assertEqual(pointer.string("seat"), struct.pack("=I", 5) + b"seat\0\0\0\0")


if __name__ == "__main__":
    unittest.main()
