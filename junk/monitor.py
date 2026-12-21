"""The extra Hyprland monitor: create it, remove it, and make sure only one copy owns it."""
import fcntl
import re
import subprocess

NAME = "junkscreen"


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


def create(width, height, run=subprocess.run):
    remove(run)  # left over from a copy that was killed
    rule = f'hl.monitor({{output="{NAME}", mode="{width}x{height}@60", position="auto-right", scale=1}})'
    for args in (("eval", rule), ("output", "create", "headless", NAME)):
        reply = _hyprctl(run, *args)
        if reply != "ok":
            raise RuntimeError(f"Hyprland refused to add the monitor: {reply}")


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
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise AlreadyRunning("junkscreen is already running")
    return handle
