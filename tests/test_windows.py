import os, subprocess, tempfile, threading, time, unittest
from pathlib import Path
from types import SimpleNamespace

from junk import desktop, firewall, h264, monitor, network, windows


class WindowsDesktopTest(unittest.TestCase):
    def test_windows_is_picked_by_platform(self):
        self.assertEqual(desktop.pick({}, platform="win32"), "windows")

    def test_films_only_the_virtual_monitor(self):
        for kind in ("jpeg", "h264"):
            args = windows.ffmpeg_args("ffmpeg", (1920, 0, 1920, 1080), kind, "libx264", (1280, 720))
            line = " ".join(args)
            self.assertIn("-offset_x 1920 -offset_y 0 -video_size 1920x1080 -i desktop", line)
            self.assertIn("scale=1280:720", line)
        self.assertIn("zerolatency", " ".join(windows.ffmpeg_args("ffmpeg", (0, 0, 8, 8), "h264", "libx264", (8, 8))))

    def test_takes_the_first_encoder_that_works(self):
        def run(cmd, **kw):
            return SimpleNamespace(returncode=0 if cmd[cmd.index("-c:v") + 1] == "h264_qsv" else 1)
        self.assertEqual(windows.encoder("ffmpeg", run), "h264_qsv")
        self.assertEqual(windows.encoder("ffmpeg", lambda *a, **k: SimpleNamespace(returncode=1)), "libx264")

    def test_monitor_is_switched_by_the_installed_tasks(self):
        ran, screens = [], [None, (1280, 0, 1920, 1080)]
        desk = windows.Windows(run=lambda cmd, **kw: ran.append(cmd) or SimpleNamespace(returncode=0),
                               find=lambda: screens.pop(0) if len(screens) > 1 else screens[0],
                               resize=lambda *a: None, ffmpeg="ffmpeg", sleep=lambda s: None)
        desk.create(1920, 1080)
        desk.remove()
        self.assertEqual([c[-1] for c in ran], [r"JunkScreen\MonitorOn", r"JunkScreen\MonitorOff"])

    def test_a_missing_driver_says_to_install(self):
        desk = windows.Windows(run=lambda *a, **k: SimpleNamespace(returncode=1), find=lambda: None,
                               resize=lambda *a: None, ffmpeg="ffmpeg", sleep=lambda s: None)
        with self.assertRaisesRegex(RuntimeError, "install.ps1"):
            desk.create(1920, 1080)

    def test_never_closes_the_desktop_or_taskbar(self):
        for name in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            self.assertFalse(windows.closable(name))
        self.assertTrue(windows.closable("Notepad"))


    def test_closing_the_window_still_removes_the_monitor(self):
        done = []
        handler = windows.close_handler(lambda: done.append("removed"))
        self.assertFalse(handler(0))  # Ctrl+C: Python's own handling does the cleanup
        self.assertEqual(done, [])
        for event in (2, 5, 6):  # window closed, log off, shut down
            handler(event)
        self.assertEqual(done, ["removed"] * 3)


class PortabilityTest(unittest.TestCase):
    def test_bursts_are_cut_without_select(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r)

        def write():
            os.write(w, b"one")
            time.sleep(0.1)
            os.write(w, b"two")
            os.close(w)

        def ready(fd, quiet):
            import select
            return bool(select.select([fd], [], [], quiet)[0])

        threading.Thread(target=write).start()
        self.assertEqual(list(h264.chunks(r, quiet=0.02, ready=ready)), [b"one", b"two"])

    def test_windows_address_and_firewall_help(self):
        self.assertEqual(network.pick_windows(["172.20.0.2", "192.168.1.5"], "192.168.1.5"),
                         ("192.168.1.5", "192.168.1.0/24"))
        self.assertIsNone(network.pick_windows(["8.8.8.8"], "8.8.8.8"))
        text = firewall.windows_help("192.168.1.0/24", [8730, 8731])
        self.assertIn("netsh advfirewall", text)
        self.assertIn("localport=8730,8731 remoteip=192.168.1.0/24", text)

    def test_only_one_copy_at_a_time(self):
        with tempfile.TemporaryDirectory() as d:
            held = monitor.lock(Path(d) / "lock")
            with self.assertRaises(monitor.AlreadyRunning):
                monitor.lock(Path(d) / "lock")
            held.close()


if __name__ == "__main__":
    unittest.main()
