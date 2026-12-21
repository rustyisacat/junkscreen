"""The extra monitor on Sway."""
import json
import subprocess


class Sway:
    def __init__(self, state, run=subprocess.run):
        self.state, self.run, self.name = state, run, None  # state remembers our output if we get killed

    def _msg(self, *args):
        return self.run(["swaymsg", "-r", *args], capture_output=True, text=True).stdout

    def _do(self, command):
        try:
            return all(r["success"] for r in json.loads(self._msg("--", command)))
        except (ValueError, KeyError, TypeError):
            return False

    def _outputs(self):
        try:
            return [o["name"] for o in json.loads(self._msg("-t", "get_outputs"))]
        except (ValueError, KeyError, TypeError):
            return []

    def create(self, width, height):
        if self.state.exists():  # left over from a copy that was killed
            self.name = self.state.read_text()
            self.remove()
        before = set(self._outputs())
        made = self._do("create_output")
        new = [n for n in self._outputs() if n not in before]
        if not made or not new:
            raise RuntimeError("Sway refused to add the monitor")
        self.name = new[0]
        self.state.write_text(self.name)
        if not self._do(f"output {self.name} mode --custom {width}x{height}@60Hz"):
            self.remove()
            raise RuntimeError(f"Sway refused the size {width}x{height}")
        return self.name

    def remove(self):
        if self.name and self.name.startswith("HEADLESS-") and self.name in self._outputs():
            self._do(f"output {self.name} unplug")
        if self.state.exists():
            self.state.unlink()

    def close_window(self, x, y):
        """Close the window shown at this spot of our monitor; never one anywhere else."""
        try:
            tree = json.loads(self._msg("-t", "get_tree"))
            ours = next(n for n in tree["nodes"] if n["name"] == self.name)
            px = ours["rect"]["x"] + x * ours["rect"]["width"]
            py = ours["rect"]["y"] + y * ours["rect"]["height"]
            under = [(floating, node["id"]) for node, floating in _views(ours, False)
                     if node.get("visible") and _holds(node["rect"], px, py)]
        except (ValueError, KeyError, StopIteration, TypeError):
            return
        if under:
            self._do(f"[con_id={max(under, key=lambda u: u[0])[1]}] kill")


def _views(node, floating):
    if node.get("pid"):
        yield node, floating
    for child in node.get("nodes", []):
        yield from _views(child, floating)
    for child in node.get("floating_nodes", []):
        yield from _views(child, True)


def _holds(rect, x, y):
    return rect["x"] <= x < rect["x"] + rect["width"] and rect["y"] <= y < rect["y"] + rect["height"]
