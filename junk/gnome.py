"""GNOME: ask its compositor (Mutter) directly for a virtual monitor and for touch.

The desktop portal cannot be used here: GNOME gives it no size for a virtual monitor, so it refuses every tap.
"""
from . import portal

RD, SC = "org.gnome.Mutter.RemoteDesktop", "org.gnome.Mutter.ScreenCast"
RD_PATH, SC_PATH = "/org/gnome/Mutter/RemoteDesktop", "/org/gnome/Mutter/ScreenCast"


class Gnome(portal.Portal):
    def __init__(self, bus=None):
        super().__init__(None, bus or Mutter())
        self.stream, self.refused = None, False

    def create(self, width, height):
        session = self.bus.call(RD, RD_PATH, RD, "CreateSession", "()", ())[0]
        name = self.bus.call(RD, session, "org.freedesktop.DBus.Properties", "Get", "(ss)",
                             (RD + ".Session", "SessionId"))[0]
        cast = self.bus.call(SC, SC_PATH, SC, "CreateSession", "(a{sv})",
                             ({"remote-desktop-session-id": ("s", name)},))[0]
        self.stream = self.bus.call(SC, cast, SC + ".Session", "RecordVirtual", "(a{sv})",
                                    ({"cursor-mode": ("u", 1), "is-platform": ("b", True)},))[0]
        self.session = session
        self.node = self.bus.start(session, self.stream)
        self.real = self.wanted = (width, height)  # the monitor takes the size the recorder asks for

    def remove(self):
        if self.session:
            self.bus.call(RD, self.session, RD + ".Session", "Stop", "()", ())
            self.session = None

    def _notify(self, method, signature, *args):
        try:
            self.bus.call(RD, self.session, RD + ".Session", method, signature, args)
        except Exception as error:  # a tap before the monitor is up must not end the connection
            if not self.refused:
                self.report(f"junkscreen: the desktop refused a tap: {error}")
                self.refused = True

    def move(self, x, y):
        self._notify("NotifyPointerMotionAbsolute", "(sdd)", self.stream, x * self.real[0], y * self.real[1])

    def down(self):
        self._notify("NotifyPointerButton", "(ib)", portal.LEFT, True)

    def up(self):
        self._notify("NotifyPointerButton", "(ib)", portal.LEFT, False)


class Mutter:
    """The few D-Bus calls Mutter needs."""

    def __init__(self):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def call(self, service, path, iface, method, signature, args):
        if signature == "(a{sv})":
            args = ({key: self.GLib.Variant(*value) for key, value in args[0].items()},)
        try:
            return self.bus.call_sync(service, path, iface, method, self.GLib.Variant(signature, args), None, 0,
                                      10000, None).unpack()
        except self.GLib.Error as error:
            raise RuntimeError(f"GNOME refused {method}: {error.message}")

    def pipewire(self):
        return None  # the recorder connects to PipeWire like any other program

    def start(self, session, stream):
        loop, node = self.GLib.MainLoop(), []

        def heard(*event):
            node.append(event[5].unpack()[0])
            loop.quit()

        watch = self.bus.signal_subscribe(SC, SC + ".Stream", "PipeWireStreamAdded", stream, None, 0, heard)
        try:
            self.call(RD, session, RD + ".Session", "Start", "()", ())
            timer = self.GLib.timeout_add_seconds(10, loop.quit)
            if not node:
                loop.run()
            if node:
                self.GLib.source_remove(timer)
        finally:
            self.bus.signal_unsubscribe(watch)
        if not node:
            raise RuntimeError("GNOME did not add a monitor")
        return node[0]
