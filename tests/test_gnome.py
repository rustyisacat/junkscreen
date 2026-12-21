import unittest

from junk import desktop, gnome


class FakeMutter:
    def __init__(self):
        self.calls, self.fail = [], False

    def call(self, service, path, iface, method, signature, args):
        if self.fail and method.startswith("Notify"):
            raise RuntimeError("no screen yet")
        self.calls.append((method, args))
        if method == "CreateSession":
            return ("/rd",) if "RemoteDesktop" in service else ("/sc",)
        if method == "Get":
            return ("session-7",)
        if method == "RecordVirtual":
            return ("/stream",)
        return ()

    def start(self, session, stream):
        self.calls.append(("Start", (session, stream)))
        return 48


class GnomeTest(unittest.TestCase):
    def make(self):
        bus = FakeMutter()
        desk = gnome.Gnome(bus)
        desk.has = lambda name: True
        desk.create(1920, 1080)
        return bus, desk

    def test_gnome_and_kde_use_different_ways(self):
        self.assertEqual(desktop.pick({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}, platform="linux"), "gnome")
        self.assertEqual(desktop.pick({"XDG_CURRENT_DESKTOP": "KDE"}, platform="linux"), "portal")

    def test_adds_a_virtual_monitor_tied_to_the_input_session(self):
        bus, desk = self.make()
        linked = next(a for m, a in bus.calls if m == "CreateSession" and a)
        self.assertEqual(linked[0]["remote-desktop-session-id"], ("s", "session-7"))
        self.assertIn("RecordVirtual", [m for m, _ in bus.calls])
        self.assertEqual(bus.calls[-1], ("Start", ("/rd", "/stream")))
        self.assertEqual(desk.node, 48)

    def test_records_that_monitor_at_the_size_asked_for(self):
        _, desk = self.make()
        line = desk.pipeline(None, "jpeg")
        self.assertIn("path=48", line)
        self.assertFalse(any(part.startswith("fd=") and part != "fd=1" for part in line))
        self.assertIn("video/x-raw,width=1920,height=1080", line)

    def test_taps_go_to_that_monitor_in_its_pixels(self):
        bus, desk = self.make()
        mouse = desk.pointer()
        mouse.move(0.5, 0.25)
        mouse.down()
        mouse.up()
        self.assertEqual(bus.calls[-3:], [("NotifyPointerMotionAbsolute", ("/stream", 960.0, 270.0)),
                                          ("NotifyPointerButton", (0x110, True)),
                                          ("NotifyPointerButton", (0x110, False))])

    def test_a_refused_tap_is_reported_once_and_does_not_drop_the_connection(self):
        bus, desk = self.make()
        said, desk.report, bus.fail = [], lambda text: said.append(text), True
        desk.move(0.5, 0.5)
        desk.down()
        self.assertEqual(len(said), 1)

    def test_removing_it_stops_the_session(self):
        bus, desk = self.make()
        desk.remove()
        desk.remove()
        self.assertEqual([m for m, _ in bus.calls].count("Stop"), 1)


if __name__ == "__main__":
    unittest.main()
