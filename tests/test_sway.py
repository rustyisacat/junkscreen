import json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace

from junk import desktop, h264, sway, video


class FakeSway:
    def __init__(self, outputs=("eDP-1",), tree=None, refuse=False):
        self.outputs, self.tree, self.refuse, self.commands, self.count = list(outputs), tree, refuse, [], 1

    def __call__(self, cmd, **kw):
        assert cmd[0] == "swaymsg"
        if "get_outputs" in cmd:
            return SimpleNamespace(stdout=json.dumps([{"name": n} for n in self.outputs]))
        if "get_tree" in cmd:
            return SimpleNamespace(stdout=json.dumps(self.tree))
        text = cmd[-1]
        self.commands.append(text)
        if text == "create_output" and not self.refuse:
            self.count += 1
            self.outputs.append(f"HEADLESS-{self.count}")
        if text.endswith(" unplug"):
            self.outputs.remove(text.split()[1])
        return SimpleNamespace(stdout=json.dumps([{"success": not self.refuse}]))


class SwayMonitorTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / "output"

    def test_create_returns_the_new_output_and_sets_its_size(self):
        run = FakeSway(["eDP-1", "HEADLESS-1"])
        ours = sway.Sway(self.state, run)
        run.count = 1
        self.assertEqual(ours.create(1920, 1080), "HEADLESS-2")
        self.assertIn("output HEADLESS-2 mode --custom 1920x1080@60Hz", run.commands)

    def test_remove_takes_only_our_output(self):
        run = FakeSway(["eDP-1", "HEADLESS-1"])
        ours = sway.Sway(self.state, run)
        ours.create(1280, 720)
        ours.remove()
        self.assertEqual(run.outputs, ["eDP-1", "HEADLESS-1"])

    def test_a_killed_copy_leaves_no_second_monitor(self):
        run = FakeSway()
        sway.Sway(self.state, run).create(1280, 720)  # never removed
        sway.Sway(self.state, run).create(1280, 720)
        self.assertEqual(len(run.outputs), 2)

    def test_refusal_is_an_error(self):
        with self.assertRaises(RuntimeError):
            sway.Sway(self.state, FakeSway(refuse=True)).create(1280, 720)


def view(ident, x, y, w=400, h=300, visible=True):
    return {"id": ident, "pid": 1, "visible": visible, "rect": {"x": x, "y": y, "width": w, "height": h},
            "nodes": [], "floating_nodes": []}


class SwayCloseTest(unittest.TestCase):
    def closed(self, tiled, floating, x, y):
        output = {"name": "HEADLESS-2", "rect": {"x": 1280, "y": 0, "width": 1920, "height": 1080},
                  "nodes": [{"id": 9, "nodes": tiled, "floating_nodes": floating}], "floating_nodes": []}
        other = {"name": "eDP-1", "rect": {"x": 0, "y": 0, "width": 1280, "height": 720},
                 "nodes": [view(50, 1280, 0)], "floating_nodes": []}
        run = FakeSway(tree={"nodes": [other, output], "floating_nodes": []})
        ours = sway.Sway(Path("/nonexistent/x"), run)
        ours.name = "HEADLESS-2"
        ours.close_window(x, y)
        return run.commands

    def test_closes_the_floating_window_over_a_tiled_one(self):
        self.assertEqual(self.closed([view(1, 1280, 0, 1920, 1080)], [view(2, 1280, 0)], 0.05, 0.05),
                         ["[con_id=2] kill"])

    def test_skips_hidden_windows_and_empty_spots(self):
        self.assertEqual(self.closed([view(1, 1280, 0, visible=False)], [], 0.05, 0.05), [])
        self.assertEqual(self.closed([view(1, 1280, 0)], [], 0.9, 0.9), [])


class DesktopTest(unittest.TestCase):
    def test_picks_the_running_desktop(self):
        self.assertEqual(desktop.pick({"HYPRLAND_INSTANCE_SIGNATURE": "x"}), "hyprland")
        self.assertEqual(desktop.pick({"SWAYSOCK": "/s"}), "sway")
        self.assertIsNone(desktop.pick({"XDG_CURRENT_DESKTOP": "XFCE"}))

    def test_recorders_film_the_named_output(self):
        for command in (video.command("HEADLESS-2"), h264.command("HEADLESS-2")):
            self.assertEqual(command[command.index("-o") + 1], "HEADLESS-2")


if __name__ == "__main__":
    unittest.main()
