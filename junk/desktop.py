"""Which desktop is running, and the handful of things that differ between them."""
import shutil
import subprocess
import sys

from . import gnome, h264, monitor, pointer, portal, sway, video, windows


def pick(env, platform=sys.platform):
    if platform == "win32":
        return "windows"
    if env.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if env.get("SWAYSOCK"):
        return "sway"
    names = env.get("XDG_CURRENT_DESKTOP", "").split(":")
    if "GNOME" in names:
        return "gnome"
    if "KDE" in names:
        return "portal"
    return None


class Wlroots:
    """Hyprland and Sway share the recorder and the virtual mouse."""
    output = None

    def jpeg(self):
        return video.record(self.output)

    def h264(self):
        return h264.record(self.output)

    def pointer(self):
        return pointer.Pointer(self.output)


class Hyprland(Wlroots):
    side = "right"

    def create(self, width, height):
        monitor.create(width, height, side=self.side)
        self.output = monitor.NAME

    def remove(self):
        monitor.remove()

    def close_window(self, x, y):
        monitor.close_window(x, y, run=subprocess.run)

    def remember_cursor(self):
        return monitor.remember_cursor(run=subprocess.run)


class Sway(sway.Sway, Wlroots):
    def create(self, width, height):
        self.output = super().create(width, height)


def open_desktop(name, runtime_dir, config):
    """(desktop, what still has to be installed for it)"""
    if name == "windows":
        need = windows.missing()
        return (None if need else windows.Windows()), need
    if name == "gnome":
        need = portal.missing()
        return (None if need else gnome.Gnome()), need
    if name == "portal":
        need = portal.missing()
        return (None if need else portal.Portal(config / "portal-token")), need
    tool = "swaymsg" if name == "sway" else "hyprctl"
    need = [c for c in (tool, "wf-recorder") if not shutil.which(c)]
    return (Sway(runtime_dir / "junkscreen.output") if name == "sway" else Hyprland()), need
