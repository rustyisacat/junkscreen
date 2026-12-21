# JunkScreen: design, every desktop and Windows

Approved in chat 2026-12-21: "make it work on all linux desktops and windows for now".

## Goal
The same `junkscreen` command, Android app and browser page work beyond Hyprland.

## Approaches
1. **One program, a small backend per desktop** (chosen): keeps the server, pairing and app.
2. Rewrite around another streaming tool (Sunshine/Moonlight): loses the browser path.

## Order
Sway, KDE, GNOME, X11, Windows. Each ships only once it has been run for real.

## A backend
Creates and removes the extra monitor, captures it (MJPEG and H.264), takes touch, closes a window.

## Non-goals
Promising every compositor: the README lists only what was tested. macOS.

## Testing
Sway headless on this machine; KDE and GNOME in containers if they run there; Windows in the
Omarchy Windows VM (software encoding only, so GPU encoders stay untested), removed afterwards.

## What the Windows work settled

- The driver is installed by `windows/install.ps1` (nefcon creates `Root\MttVDD`), pinned to release 26.12.3.
- The screen is switched with two scheduled tasks running as administrator, so JunkScreen itself runs without it.
- Capture is `gdigrab`: it works without a graphics card. `ddagrab` could not start in the VM.
- Closing the console window does not unwind Python, so a console handler removes the screen.

## What the GNOME test changed

- GNOME does not go through the portal. It gives the portal no size for a virtual monitor, so
  xdg-desktop-portal (1.22) refuses every absolute pointer position. `junk/gnome.py` talks to Mutter directly.
- The portal path (KDE) reports missing "remote interaction" permission and does not remember such a grant.
- Without a VA-API encoder the portal and GNOME paths fall back to x264 or OpenH264.
