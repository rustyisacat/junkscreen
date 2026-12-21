import tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from junk import monitor


class Fake:
    def __init__(self, reply="ok"):
        self.calls, self.reply = [], reply

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        return SimpleNamespace(stdout=self.reply + "\n", returncode=0)


class MonitorTest(unittest.TestCase):
    def test_parse_size(self):
        self.assertEqual(monitor.parse_size("1920x1200"), (1920, 1200))
        for bad in ("0x0", "abc", "1281x720", "5000x720", "1280"):
            with self.assertRaises(ValueError, msg=bad):
                monitor.parse_size(bad)

    def test_create_removes_stale_then_sets_rule_then_adds(self):
        run = Fake()
        monitor.create(1280, 720, run=run)
        self.assertEqual(run.calls[0], ["hyprctl", "output", "remove", "junkscreen"])
        self.assertEqual(run.calls[1][:2], ["hyprctl", "eval"])
        self.assertIn('mode="1280x720@60"', run.calls[1][2])
        self.assertEqual(run.calls[2], ["hyprctl", "output", "create", "headless", "junkscreen"])

    def test_create_fails_when_hyprland_refuses(self):
        with self.assertRaises(RuntimeError):
            monitor.create(1280, 720, run=Fake("nope"))

    def test_second_copy_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            held = monitor.lock(Path(d) / "lock")
            with self.assertRaises(monitor.AlreadyRunning):
                monitor.lock(Path(d) / "lock")
            held.close()


if __name__ == "__main__":
    unittest.main()
