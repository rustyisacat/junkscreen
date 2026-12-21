"""Windows: a virtual display driver for the monitor, ffmpeg for the picture, user32 for touch."""
import ctypes
import os
import shutil
import subprocess
import tempfile
import time

TASKS = "JunkScreen\\"
DRIVER = "Virtual Display Driver"
ENCODERS = ("h264_nvenc", "h264_qsv", "h264_amf")  # graphics-card encoders, tried in this order
NEVER_CLOSE = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
HIDDEN = 0x08000000  # CREATE_NO_WINDOW


def close_handler(cleanup):
    """For the console events that kill the program without unwinding it."""
    def handle(event):
        if event in (2, 5, 6):  # window closed, log off, shut down
            cleanup()
            return True
        return False
    return handle


def on_console_close(cleanup):
    from ctypes import wintypes
    kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
    handler = kind(close_handler(cleanup))
    ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, True)
    return handler  # the caller keeps it alive


def closable(window_class):
    return window_class not in NEVER_CLOSE


def ffmpeg_args(ffmpeg, area, kind, codec, size):
    left, top, width, height = area
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "gdigrab", "-framerate",
            "30" if kind == "jpeg" else "60", "-offset_x", str(left), "-offset_y", str(top),
            "-video_size", f"{width}x{height}", "-i", "desktop", "-vf", "scale=%d:%d" % size]
    if kind == "jpeg":
        return args + ["-c:v", "mjpeg", "-q:v", "5", "-pix_fmt", "yuvj420p", "-f", "mjpeg", "-flush_packets", "1", "-"]
    tune = ["-preset", "ultrafast", "-tune", "zerolatency"] if codec == "libx264" else []
    return args + ["-c:v", codec, *tune, "-pix_fmt", "yuv420p", "-b:v", "16M", "-g", "60", "-bf", "0",
                   "-f", "h264", "-flush_packets", "1", "-"]


def encoder(ffmpeg, run=subprocess.run):
    for codec in ENCODERS:
        probe = [ffmpeg, "-loglevel", "quiet", "-f", "lavfi", "-i", "color=s=640x480:d=0.1", "-c:v", codec,
                 "-f", "null", "-"]
        if run(probe, capture_output=True).returncode == 0:
            return codec
    return "libx264"


def find_ffmpeg():
    links = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe")
    return shutil.which("ffmpeg") or (links if os.path.exists(links) else None)


class Windows:
    def __init__(self, run=subprocess.run, find=None, resize=None, ffmpeg=None, sleep=time.sleep):
        self.run, self.find, self.resize = run, find or find_screen, resize or resize_screen
        self.ffmpeg, self.sleep = ffmpeg or find_ffmpeg(), sleep
        self.size, self.codec = (1920, 1080), None

    def _task(self, name):
        return self.run(["schtasks", "/run", "/tn", TASKS + name], capture_output=True).returncode == 0

    def create(self, width, height):
        ran = self._task("MonitorOn")
        for _ in range(40):
            if ran and self.find():
                break
            self.sleep(0.25)
        else:
            raise RuntimeError("the virtual monitor did not appear; run windows\\install.ps1 first")
        self.size = (width, height)
        self.resize(width, height)

    def remove(self):
        self._task("MonitorOff")

    def _record(self, kind):
        area = self.find()
        if not area:
            raise OSError("the virtual monitor is gone")
        if kind == "h264" and not self.codec:
            self.codec = encoder(self.ffmpeg)
        log = tempfile.TemporaryFile()
        proc = subprocess.Popen(ffmpeg_args(self.ffmpeg, area, kind, self.codec, self.size), stdout=subprocess.PIPE,
                                stderr=log, stdin=subprocess.DEVNULL, bufsize=0,
                                creationflags=HIDDEN if os.name == "nt" else 0)
        proc.log = log
        return proc

    def jpeg(self):
        return self._record("jpeg")

    def h264(self):
        return self._record("h264")

    def pointer(self):
        return Mouse(self.find)

    def close_window(self, x, y):
        """Ask the window shown at this spot of our monitor to close."""
        area = self.find()
        if not area:
            return
        from ctypes import wintypes
        user = ctypes.windll.user32
        point = wintypes.POINT(int(area[0] + x * (area[2] - 1)), int(area[1] + y * (area[3] - 1)))
        user.WindowFromPoint.restype = user.GetAncestor.restype = wintypes.HWND
        window = user.GetAncestor(user.WindowFromPoint(point), 2)  # the top window, not a button inside it
        if window:
            name = ctypes.create_unicode_buffer(256)
            user.GetClassNameW(wintypes.HWND(window), name, 256)
            if closable(name.value):
                user.PostMessageW(wintypes.HWND(window), 0x10, 0, 0)  # WM_CLOSE: apps can still ask to save


def _user32():
    user = ctypes.windll.user32
    user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # real pixels on scaled screens
    return user


def _adapter():
    """The display Windows made for the virtual driver, like \\\\.\\DISPLAY3, if it is switched on."""
    from ctypes import wintypes

    class Device(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("name", wintypes.WCHAR * 32), ("string", wintypes.WCHAR * 128),
                    ("flags", wintypes.DWORD), ("id", wintypes.WCHAR * 128), ("key", wintypes.WCHAR * 128)]

    device = Device()
    device.cb = ctypes.sizeof(device)
    for number in range(64):
        if not _user32().EnumDisplayDevicesW(None, number, ctypes.byref(device), 0):
            return None
        if DRIVER in device.string and device.flags & 1:  # attached to the desktop
            return device.name


class _Mode(ctypes.Structure):  # DEVMODEW, display fields
    _fields_ = [("device", ctypes.c_wchar * 32), ("spec", ctypes.c_uint16), ("driver", ctypes.c_uint16),
                ("size", ctypes.c_uint16), ("extra", ctypes.c_uint16), ("fields", ctypes.c_uint32),
                ("x", ctypes.c_int32), ("y", ctypes.c_int32), ("orientation", ctypes.c_uint32),
                ("fixed", ctypes.c_uint32), ("color", ctypes.c_int16), ("duplex", ctypes.c_int16),
                ("yres", ctypes.c_int16), ("tt", ctypes.c_int16), ("collate", ctypes.c_int16),
                ("form", ctypes.c_wchar * 32), ("logpixels", ctypes.c_uint16), ("bits", ctypes.c_uint32),
                ("width", ctypes.c_uint32), ("height", ctypes.c_uint32), ("flags", ctypes.c_uint32),
                ("frequency", ctypes.c_uint32), ("rest", ctypes.c_uint32 * 8)]


def _mode(name):
    mode = _Mode()
    mode.size = ctypes.sizeof(mode)
    return mode if _user32().EnumDisplaySettingsW(name, -1, ctypes.byref(mode)) else None


def find_screen():
    """(left, top, width, height) of the virtual monitor in real pixels."""
    name = _adapter()
    mode = name and _mode(name)
    return (mode.x, mode.y, mode.width, mode.height) if mode else None


def resize_screen(width, height):
    """Ask for this size; if the driver has no such mode the picture is scaled instead."""
    name = _adapter()
    mode = name and _mode(name)
    if mode:
        mode.width, mode.height = width, height
        mode.fields = 0x80000 | 0x100000
        _user32().ChangeDisplaySettingsExW(name, ctypes.byref(mode), None, 0, None)


class _MouseInput(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("data", ctypes.c_uint32), ("flags", ctypes.c_uint32),
                ("time", ctypes.c_uint32), ("extra", ctypes.c_size_t)]


class _Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("mouse", _MouseInput)]


class Mouse:
    MOVE, DOWN, UP, VIRTUAL, ABSOLUTE = 0x1, 0x2, 0x4, 0x4000, 0x8000

    def __init__(self, find):
        self.find = find

    def _send(self, flags, dx=0, dy=0):
        event = _Input(0, _MouseInput(dx, dy, 0, flags, 0, 0))
        _user32().SendInput(1, ctypes.byref(event), ctypes.sizeof(event))

    def move(self, x, y):
        area = self.find()
        if not area:
            return
        user = _user32()
        left, top, width, height = (user.GetSystemMetrics(n) for n in (76, 77, 78, 79))  # all screens together
        px, py = area[0] + x * (area[2] - 1), area[1] + y * (area[3] - 1)
        self._send(self.MOVE | self.ABSOLUTE | self.VIRTUAL, round((px - left) * 65535 / max(1, width - 1)),
                   round((py - top) * 65535 / max(1, height - 1)))

    def down(self):
        self._send(self.DOWN)

    def up(self):
        self._send(self.UP)

    def close(self):
        pass


def pipe_ready(fd, quiet):
    """select() for a pipe, which Windows does not have."""
    import msvcrt
    handle, waiting = msvcrt.get_osfhandle(fd), ctypes.c_uint32()
    end = time.perf_counter() + quiet
    while True:
        if not ctypes.windll.kernel32.PeekNamedPipe(ctypes.c_void_p(handle), None, 0, None, ctypes.byref(waiting), None):
            return True  # closed: let the read find out
        if waiting.value:
            return True
        if time.perf_counter() >= end:
            return False
        time.sleep(0.0005)


def missing():
    return [] if find_ffmpeg() else ["ffmpeg"]
