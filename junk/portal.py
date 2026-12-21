"""KDE and GNOME: the extra monitor, its picture and touch, all through the desktop's own portal."""
import itertools
import os
import shutil
import subprocess
import tempfile

LEFT = 0x110
H264 = (("vah264enc", ["bitrate=16000", "key-int-max=60", "b-frames=0", "target-usage=7"]),
        ("x264enc", ["tune=zerolatency", "speed-preset=ultrafast", "bitrate=16000", "key-int-max=60"]),
        ("openh264enc", ["bitrate=16000000", "gop-size=60", "complexity=low"]))


def _has_element(name):
    return subprocess.run(["gst-inspect-1.0", "--exists", name]).returncode == 0


class Portal:
    def __init__(self, token, bus=None):
        self.report, self.has = print, _has_element
        self.token, self.bus = token, bus or DBus()
        self.session = self.node = None
        self.real = self.wanted = (0, 0)

    def create(self, width, height):
        text = lambda value: ("s", value)
        number = lambda value: ("u", value)
        self.session = self.bus.request("RemoteDesktop", "CreateSession", "(a{sv})", (),
                                        {"session_handle_token": text("junkscreen")})["session_handle"]
        devices = {"types": number(3), "persist_mode": number(2)}  # mouse and keyboard; ask only once
        if self.token.exists():
            devices["restore_token"] = text(self.token.read_text())
        self.bus.request("RemoteDesktop", "SelectDevices", "(oa{sv})", (self.session,), devices)
        self.bus.request("ScreenCast", "SelectSources", "(oa{sv})", (self.session,),
                         {"types": number(4), "cursor_mode": number(2)})  # a virtual monitor, cursor drawn in
        started = self.bus.request("RemoteDesktop", "Start", "(osa{sv})", (self.session, ""), {})
        if not started.get("streams"):
            raise RuntimeError("the desktop did not add a monitor")
        self.node, properties = started["streams"][0]
        self.wanted = (width, height)
        self.real = tuple(properties.get("size") or self.wanted)  # GNOME sizes it from what we ask for
        if not started.get("devices", 0) & 2:
            self.token.unlink(missing_ok=True)  # remembering this would keep touch off for good
            self.report("junkscreen: touch will not work: in your desktop's sharing box, turn on "
                        '"Allow Remote Interaction", then start junkscreen again.')
        elif started.get("restore_token"):
            self.token.parent.mkdir(parents=True, exist_ok=True)
            self.token.touch(mode=0o600)
            self.token.write_text(started["restore_token"])

    def remove(self):
        if self.session:
            self.bus.close(self.session)
            self.session = None

    def _notify(self, method, signature, *args):
        self.bus.call("RemoteDesktop", method, signature, args)

    def move(self, x, y):
        self._notify("NotifyPointerMotionAbsolute", "(oa{sv}udd)", self.node, x * self.real[0], y * self.real[1])

    def down(self):
        self._notify("NotifyPointerButton", "(oa{sv}iu)", LEFT, 1)

    def up(self):
        self._notify("NotifyPointerButton", "(oa{sv}iu)", LEFT, 0)

    def pointer(self):
        return Mouse(self)

    def close_window(self, x, y):
        """Nothing: no portal says what is under the fingers, and Alt+F4 could hit a window elsewhere."""

    def pipeline(self, fd, kind):
        real = "video/x-raw,width=%d,height=%d" % self.real
        wanted = "video/x-raw,width=%d,height=%d" % self.wanted
        encode = ["jpegenc", "quality=80"] if kind == "jpeg" else self._h264()
        return ["gst-launch-1.0", "-q", "pipewiresrc", *([] if fd is None else [f"fd={fd}"]), f"path={self.node}", "always-copy=true",
                "keepalive-time=200", "!", real, "!", "videoconvert", "!", "videoscale", "!", wanted, "!",
                *encode, "!", "fdsink", "fd=1"]

    def _h264(self):
        """The graphics chip's encoder if there is one, else one that runs on the processor."""
        for name, settings in H264:
            if self.has(name):
                return [name, *settings, "!", "video/x-h264,stream-format=byte-stream"]
        raise OSError("no H.264 encoder: install gst-plugin-va (graphics chip) or gst-plugins-ugly (processor)")

    def _record(self, kind):
        fd = self.bus.pipewire()  # each recorder needs its own connection
        log = tempfile.TemporaryFile()
        try:
            proc = subprocess.Popen(self.pipeline(fd, kind), stdout=subprocess.PIPE, stderr=log, bufsize=0,
                                    pass_fds=[] if fd is None else [fd])
        finally:
            if fd is not None:
                os.close(fd)
        proc.log = log
        return proc

    def jpeg(self):
        return self._record("jpeg")

    def h264(self):
        return self._record("h264")


class Mouse:
    def __init__(self, portal):
        self.move, self.down, self.up = portal.move, portal.down, portal.up

    def close(self):
        pass


def missing():
    """What has to be installed before the portal can be used."""
    need = []
    try:
        import gi  # noqa: F401
    except ImportError:
        need.append("python-gobject")
    if not shutil.which("gst-launch-1.0"):
        need.append("gstreamer")
    elif subprocess.run(["gst-inspect-1.0", "--exists", "pipewiresrc"]).returncode:
        need.append("gst-plugin-pipewire")
    return need


class DBus:
    """The few D-Bus calls the portal needs."""
    NAME, PATH = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"

    def __init__(self):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.me = self.bus.get_unique_name()[1:].replace(".", "_")
        self.count = itertools.count()
        self.session = None

    def _options(self, options):
        return {key: self.GLib.Variant(*value) for key, value in options.items()}

    def request(self, iface, method, signature, args, options):
        token = f"junkscreen{next(self.count)}"
        path = f"{self.PATH}/request/{self.me}/{token}"
        loop, answer = self.GLib.MainLoop(), []

        def heard(*event):
            answer.append(event[5].unpack())
            loop.quit()

        watch = self.bus.signal_subscribe(self.NAME, "org.freedesktop.portal.Request", "Response", path, None, 0, heard)
        options = self._options(dict(options, handle_token=("s", token)))
        try:
            self.bus.call_sync(self.NAME, self.PATH, f"org.freedesktop.portal.{iface}", method,
                               self.GLib.Variant(signature, (*args, options)), None, 0, -1, None)
            timer = self.GLib.timeout_add_seconds(120, loop.quit)  # the first run waits for a person
            if not answer:
                loop.run()
            if answer:
                self.GLib.source_remove(timer)
        except self.GLib.Error as error:
            raise RuntimeError(f"your desktop refused {method}: {error.message}")
        finally:
            self.bus.signal_unsubscribe(watch)
        if not answer or answer[0][0]:
            raise RuntimeError("screen sharing was not allowed")
        result = answer[0][1]
        if method == "CreateSession":
            self.session = result["session_handle"]
        return result

    def call(self, iface, method, signature, args):
        self.bus.call_sync(self.NAME, self.PATH, f"org.freedesktop.portal.{iface}", method,
                           self.GLib.Variant(signature, (self.session, {}, *args)), None, 0, -1, None)

    def pipewire(self):
        reply, fds = self.bus.call_with_unix_fd_list_sync(
            self.NAME, self.PATH, "org.freedesktop.portal.ScreenCast", "OpenPipeWireRemote",
            self.GLib.Variant("(oa{sv})", (self.session, {})), None, 0, -1, None, None)
        return fds.get(reply.unpack()[0])

    def close(self, session):
        self.bus.call_sync(self.NAME, session, "org.freedesktop.portal.Session", "Close", None, None, 0, -1, None)
