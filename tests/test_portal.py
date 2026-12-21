import tempfile, unittest
from pathlib import Path

from junk import desktop, portal


class FakeBus:
    def __init__(self, size=(1920, 1080)):
        self.size, self.requests, self.calls, self.closed = size, [], [], False
        self.devices = 3  # keyboard and pointer granted

    def request(self, iface, method, signature, args, options):
        self.requests.append((iface, method, options))
        if method == "CreateSession":
            return {"session_handle": "/s"}
        if method == "Start":
            props = {"size": self.size} if self.size else {}
            return {"streams": [(44, props)], "restore_token": "tok2", "devices": self.devices}
        return {}

    def call(self, iface, method, signature, args):
        self.calls.append((method, args))

    def pipewire(self):
        return 99

    def close(self, session):
        self.closed = True


class PortalTest(unittest.TestCase):
    def make(self, bus=None):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.token = Path(folder.name) / "portal-token"
        desk = portal.Portal(self.token, bus or FakeBus())
        desk.has = lambda name: True  # not whatever this computer happens to have
        return desk

    def options(self, bus, method):
        return next(o for _, m, o in bus.requests if m == method)

    def test_asks_for_a_virtual_monitor_with_mouse_and_keyboard(self):
        bus = FakeBus()
        self.make(bus).create(1920, 1080)
        self.assertEqual(self.options(bus, "SelectSources")["types"], ("u", 4))
        self.assertEqual(self.options(bus, "SelectDevices")["types"], ("u", 3))

    def test_remembers_permission_between_runs(self):
        bus = FakeBus()
        desk = self.make(bus)
        desk.create(1920, 1080)
        self.assertEqual(self.token.read_text(), "tok2")
        self.assertEqual(self.token.stat().st_mode & 0o777, 0o600)
        again = FakeBus()
        portal.Portal(self.token, again).create(1920, 1080)
        self.assertEqual(self.options(again, "SelectDevices")["restore_token"], ("s", "tok2"))

    def test_without_remote_interaction_it_says_so_and_asks_again_next_time(self):
        bus, said = FakeBus(), []
        bus.devices = 0  # GNOME's switch left off: picture only
        desk = self.make(bus)
        desk.report = said.append
        self.token.write_text("old")
        desk.create(1920, 1080)
        self.assertIn("Allow Remote Interaction", said[0])
        self.assertFalse(self.token.exists())

    def test_encodes_without_a_graphics_chip_encoder(self):
        desk = self.make()
        desk.create(1920, 1080)
        for present, used in (({"vah264enc", "x264enc"}, "vah264enc"), ({"x264enc", "openh264enc"}, "x264enc"),
                              ({"openh264enc"}, "openh264enc")):
            desk.has = present.__contains__
            line = desk.pipeline(7, "h264")
            self.assertIn(used, line)
            self.assertIn("video/x-h264,stream-format=byte-stream", line)

    def test_no_h264_encoder_at_all_is_explained(self):
        desk = self.make()
        desk.create(1920, 1080)
        desk.has = lambda name: False
        with self.assertRaisesRegex(OSError, "gst-plugin-va"):
            desk.pipeline(7, "h264")

    def test_pointer_moves_in_monitor_pixels(self):
        bus = FakeBus()
        desk = self.make(bus)
        desk.create(1920, 1080)
        mouse = desk.pointer()
        mouse.move(0.5, 0.25)
        mouse.down()
        mouse.up()
        self.assertEqual(bus.calls[0], ("NotifyPointerMotionAbsolute", (44, 960.0, 270.0)))
        self.assertEqual([c[1] for c in bus.calls[1:]], [(272, 1), (272, 0)])

    def test_three_fingers_close_nothing_because_the_portal_cannot_say_what_is_there(self):
        bus = FakeBus()
        desk = self.make(bus)
        desk.create(1920, 1080)
        before = len(bus.calls)
        desk.close_window(0.5, 0.5)
        self.assertEqual(bus.calls[before:], [])

    def test_picture_is_scaled_to_the_size_asked_for(self):
        desk = self.make(FakeBus(size=(1920, 1080)))
        desk.create(1280, 720)
        for kind, encoder in (("jpeg", "jpegenc"), ("h264", "vah264enc")):
            line = " ".join(desk.pipeline(99, kind))
            self.assertIn("fd=99 path=44", line)
            self.assertIn("width=1920,height=1080", line)
            self.assertIn("width=1280,height=720", line)
            self.assertIn(encoder, line)

    def test_remove_ends_the_session_and_the_monitor(self):
        bus = FakeBus()
        desk = self.make(bus)
        desk.create(1280, 720)
        desk.remove()
        self.assertTrue(bus.closed)

    def test_kde_uses_the_portal(self):
        self.assertEqual(desktop.pick({"XDG_CURRENT_DESKTOP": "KDE"}), "portal")


if __name__ == "__main__":
    unittest.main()
