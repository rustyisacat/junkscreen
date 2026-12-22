import json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace

from junk import monitor


class Hypr:
    def __init__(self):
        self.evals, self.killed = [], []

    def __call__(self, cmd, **kw):
        if cmd[0] == "pkill":
            self.killed.append(cmd[1:])
        if cmd[1] == "eval":
            self.evals.append(cmd[2])
        if cmd[-1] == "monitors":
            return SimpleNamespace(stdout=json.dumps([{"name": "junkscreen", "width": 1280, "height": 720}]))
        return SimpleNamespace(stdout="ok")


class SideTest(unittest.TestCase):
    def test_create_puts_the_monitor_on_the_chosen_side(self):
        for side, position in [("left", "auto-left"), ("right", "auto-right"),
                               ("above", "auto-up"), ("below", "auto-down")]:
            hypr = Hypr()
            monitor.create(1920, 1080, run=hypr, side=side)
            self.assertIn(f'position="{position}"', hypr.evals[0])

    def test_a_running_monitor_moves_and_keeps_its_size(self):
        hypr = Hypr()
        monitor.place("left", run=hypr)
        self.assertEqual(hypr.evals, ['hl.monitor({output="junkscreen", mode="1280x720@60", '
                                      'position="auto-left", scale=1})'])

    def test_a_move_restarts_our_recorders(self):  # they keep filming the old spot otherwise
        hypr = Hypr()
        monitor.place("left", run=hypr)
        self.assertEqual(hypr.killed, [["-INT", "-f", "^wf-recorder -y -o junkscreen "]])

    def test_the_choice_is_remembered(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "new"
            self.assertEqual(monitor.side(config, None), "right")
            self.assertEqual(monitor.side(config, "left"), "left")
            self.assertEqual(monitor.side(config, None), "left")
            (config / "side").write_text("sideways")
            self.assertEqual(monitor.side(config, None), "right")
