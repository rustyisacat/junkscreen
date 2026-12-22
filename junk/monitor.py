"""The extra Hyprland monitor: create it and remove it. Also the one-copy lock every desktop uses."""
import json
import os
import re
import subprocess

NAME = "junkscreen"
SIDES = {"right": "auto-right", "left": "auto-left", "above": "auto-up", "below": "auto-down"}


class AlreadyRunning(Exception):
    pass


def parse_size(text):
    match = re.fullmatch(r"(\d+)x(\d+)", text)
    if match:
        width, height = int(match[1]), int(match[2])
        if all(320 <= n <= 3840 and n % 2 == 0 for n in (width, height)):
            return width, height
    raise ValueError("size must look like 1280x720, with even numbers from 320 to 3840")


def _hyprctl(run, *args):
    done = run(["hyprctl", *args], capture_output=True, text=True)
    return done.stdout.strip()


def remove(run=subprocess.run):
    _hyprctl(run, "output", "remove", NAME)


def side(config, asked):
    """Which side of the other screens ours goes on; the last one asked for is remembered."""
    saved = config / "side"
    if asked:
        config.mkdir(parents=True, exist_ok=True)
        saved.write_text(asked)
        return asked
    text = saved.read_text().strip() if saved.exists() else ""
    return text if text in SIDES else "right"


def _rule(width, height, where):
    return f'hl.monitor({{output="{NAME}", mode="{width}x{height}@60", position="{SIDES[where]}", scale=1}})'


def place(where, run=subprocess.run):
    """Move the monitor of a JunkScreen that is already running."""
    try:
        ours = next(m for m in json.loads(_hyprctl(run, "-j", "monitors")) if m["name"] == NAME)
        rule = _rule(ours["width"], ours["height"], where)
    except (ValueError, KeyError, StopIteration, TypeError):
        return False
    if _hyprctl(run, "eval", rule) != "ok":
        return False
    # a recorder reads the monitor's spot once, when it starts; the running copy starts a new one
    run(["pkill", "-INT", "-f", f"^wf-recorder -y -o {NAME} "], capture_output=True)
    return True


def create(width, height, run=subprocess.run, side="right"):
    remove(run)  # left over from a copy that was killed
    rule = _rule(width, height, side)
    for args in (("eval", rule), ("output", "create", "headless", NAME)):
        reply = _hyprctl(run, *args)
        if reply != "ok":
            raise RuntimeError(f"Hyprland refused to add the monitor: {reply}")


def remember_cursor(run=subprocess.run):
    """A touch moves the one cursor to our monitor; this returns how to put it back."""
    try:
        spot = json.loads(_hyprctl(run, "-j", "cursorpos"))
        move = f'hl.dispatch(hl.dsp.cursor.move({{x={int(spot["x"])}, y={int(spot["y"])}}}))'
    except (ValueError, KeyError, TypeError, OSError):
        return None
    return lambda: _hyprctl(run, "eval", move)


def close_window(x, y, run=subprocess.run):
    """Close the window shown at this spot of our monitor; never one anywhere else."""
    try:
        screens = json.loads(_hyprctl(run, "-j", "monitors"))
        clients = json.loads(_hyprctl(run, "-j", "clients"))
        ours = next(m for m in screens if m["name"] == NAME)
        px = ours["x"] + x * ours["width"] / ours["scale"]
        py = ours["y"] + y * ours["height"] / ours["scale"]
        special = ours.get("specialWorkspace", {}).get("id", 0)
        shown = (special, ours["activeWorkspace"]["id"])
        under = [c for c in clients
                 if c["monitor"] == ours["id"] and c["mapped"] and not c["hidden"]
                 and c["workspace"]["id"] in shown and c["workspace"]["id"]
                 and c["at"][0] <= px < c["at"][0] + c["size"][0] and c["at"][1] <= py < c["at"][1] + c["size"][1]]
    except (ValueError, KeyError, StopIteration, TypeError):
        return
    if under:  # scratchpad over floating over tiled, then the most recently used
        top = min(under, key=lambda c: (c["workspace"]["id"] != special, not c["floating"], c["focusHistoryID"]))
        _hyprctl(run, "eval", f'hl.dispatch(hl.dsp.window.close({{window="address:{top["address"]}"}}))')


def cleanup(steps):
    """Run every step: one failure must not leave the monitor behind."""
    for step in steps:
        try:
            step()
        except Exception as error:
            print(f"junkscreen: cleanup step failed: {error}")


def lock(path):
    handle = open(path, "w")
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise AlreadyRunning("junkscreen is already running")
    return handle
