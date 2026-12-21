"""Which desktop is running, and the handful of things that differ between them."""
import subprocess

from . import monitor, sway


def pick(env):
    if env.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if env.get("SWAYSOCK"):
        return "sway"
    return None


class Hyprland:
    def create(self, width, height):
        monitor.create(width, height)
        return monitor.NAME

    def remove(self):
        monitor.remove()

    def close_window(self, x, y):
        monitor.close_window(x, y, run=subprocess.run)


def open_desktop(name, runtime_dir):
    """(desktop, the command it needs)"""
    if name == "sway":
        return sway.Sway(runtime_dir / "junkscreen.output"), "swaymsg"
    return Hyprland(), "hyprctl"
