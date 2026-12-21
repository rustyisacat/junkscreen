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
