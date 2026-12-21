import json, unittest
from types import SimpleNamespace

from junk import monitor, pointer
from tests.test_pointer import FakePointer


def win(address, at, size=(400, 300), monitor_id=1, ws=31, floating=False, focus=1):
    return {"address": address, "at": list(at), "size": list(size), "monitor": monitor_id, "workspace": {"id": ws},
            "floating": floating, "focusHistoryID": focus, "mapped": True, "hidden": False}


class Hypr:
    def __init__(self, clients, special=0):
        self.clients, self.evals = clients, []
        self.monitors = [{"id": 0, "name": "eDP-1", "x": 0, "y": 0, "width": 1920, "height": 1200, "scale": 1,
                          "activeWorkspace": {"id": 11}, "specialWorkspace": {"id": 0}},
                         {"id": 1, "name": "junkscreen", "x": 1920, "y": 0, "width": 1920, "height": 1080, "scale": 1,
                          "activeWorkspace": {"id": 31}, "specialWorkspace": {"id": special}}]

    def __call__(self, cmd, **kw):
        if cmd[1] == "eval":
            self.evals.append(cmd[2])
            return SimpleNamespace(stdout="ok\n")
        return SimpleNamespace(stdout=json.dumps(self.monitors if cmd[-1] == "monitors" else self.clients))


class CloseWindowTest(unittest.TestCase):
    def closed(self, clients, x, y, **kw):
        hypr = Hypr(clients, **kw)
        monitor.close_window(x, y, run=hypr)
        return [e.split("address:")[1].split('"')[0] for e in hypr.evals]

    def test_closes_the_window_under_the_fingers(self):
        clients = [win("0xa", (1920, 0)), win("0xb", (3000, 500))]
        self.assertEqual(self.closed(clients, 100 / 1920, 100 / 1080), ["0xa"])

    def test_nothing_under_the_fingers_closes_nothing(self):
        self.assertEqual(self.closed([win("0xa", (1920, 0))], 0.9, 0.9), [])

    def test_never_touches_other_monitors_or_hidden_workspaces(self):
        clients = [win("0xlaptop", (1920, 0), monitor_id=0, ws=11), win("0xaway", (1920, 0), ws=32),
                   dict(win("0xhidden", (1920, 0)), hidden=True)]
        self.assertEqual(self.closed(clients, 0.05, 0.05), [])

    def test_takes_the_one_on_top(self):
        clients = [win("0xtiled", (1920, 0), focus=0), win("0xfloat", (1920, 0), floating=True, focus=5),
                   win("0xolder", (1920, 0), floating=True, focus=9)]
        self.assertEqual(self.closed(clients, 0.05, 0.05), ["0xfloat"])

    def test_an_open_scratchpad_is_on_top(self):
        clients = [win("0xunder", (1920, 0), floating=True, focus=0), win("0xpad", (1920, 0), ws=-98)]
        self.assertEqual(self.closed(clients, 0.05, 0.05, special=-98), ["0xpad"])


class CloseMessageTest(unittest.TestCase):
    def setUp(self):
        self.now, self.p, self.closed = 10.0, FakePointer(), []
        self.touch = pointer.Touch(self.p, clock=lambda: self.now, close=lambda x, y: self.closed.append((x, y)))

    def test_close_releases_a_held_button_first(self):
        self.touch.handle({"t": "down", "x": 0.1, "y": 0.1})
        self.touch.handle({"t": "close", "x": 0.5, "y": 0.5})
        self.assertEqual(self.p.log[-1], "up")
        self.assertEqual(self.closed, [(0.5, 0.5)])

    def test_repeats_and_bad_points_are_ignored(self):
        for x in (0.5, 0.5, 2, None):
            self.touch.handle({"t": "close", "x": x, "y": 0.5})
        self.assertEqual(len(self.closed), 1)
        self.now += 1
        self.touch.handle({"t": "close", "x": 0.5, "y": 0.5})
        self.assertEqual(len(self.closed), 2)


if __name__ == "__main__":
    unittest.main()
