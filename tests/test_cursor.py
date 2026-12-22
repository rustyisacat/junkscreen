import unittest
from types import SimpleNamespace

from junk import monitor, pointer
from tests.test_pointer import FakePointer


def touch_with_home(log):
    fake = FakePointer()
    fake.calls = log
    return pointer.Touch(fake, home=lambda: log.append("remember") or (lambda: log.append("restore")),
                         clock=lambda: 0.0, close=lambda x, y: log.append("close"))


def send(touch, kind):
    touch.handle({"t": kind, "x": 0.5, "y": 0.5})


class ReturnCursorTest(unittest.TestCase):
    def test_cursor_goes_back_after_the_finger_lifts(self):
        log = []
        touch = touch_with_home(log)
        for kind in ("down", "move", "up"):
            send(touch, kind)
        self.assertEqual((log[0], log[-1]), ("remember", "restore"))
        self.assertEqual((log.count("remember"), log.count("restore")), (1, 1))

    def test_cursor_goes_back_before_a_three_finger_close(self):
        log = []
        touch = touch_with_home(log)
        send(touch, "down")
        send(touch, "close")
        self.assertEqual(log[-2:], ["restore", "close"])

    def test_cursor_goes_back_when_the_device_drops_mid_touch(self):
        log = []
        touch = touch_with_home(log)
        send(touch, "down")
        touch.release()
        self.assertEqual(log[-1], "restore")


class HyprlandCursorTest(unittest.TestCase):
    def test_moves_the_cursor_back_to_where_it_was(self):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return SimpleNamespace(stdout='{"x": 900, "y": 600}' if cmd[-1] == "cursorpos" else "ok")

        monitor.remember_cursor(run=run)()
        self.assertEqual(calls[-1], ["hyprctl", "eval", "hl.dispatch(hl.dsp.cursor.move({x=900, y=600}))"])

    def test_an_unreadable_position_restores_nothing(self):
        self.assertIsNone(monitor.remember_cursor(run=lambda *a, **kw: SimpleNamespace(stdout="nope")))
