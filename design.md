# JunkScreen: design, step 1

## Intent
A public GitHub repo people want to star because it is useful: turn any old device with a
web browser into a real second monitor. "tabscreen" is already used by other repos.

Order agreed: 1. browser version (this doc), 2. Android app over USB, 3. OS image for the
Galaxy View.

## Goals
- One command on the computer, scan a QR code, the device is a new monitor.
- A true extra monitor (drag windows onto it), not a mirror.
- Tap and drag on the device work as mouse input.
- Nothing to install on the device.
- Stopping the command removes the extra monitor.
- Success on the Galaxy View (Android 7): text is readable and dragging a window feels
  usable over home Wi-Fi.

## Not in step 1
Audio, multi-finger gestures, several devices at once, desktops other than Hyprland,
Windows, macOS, use over the internet, the Android app, the OS image.

## Would count as failure
Needing manual config, a setup longer than the README's first screen, leaving a ghost
monitor behind, or letting anyone else on the Wi-Fi see or control the screen.

## Constraints
- First host: Hyprland 0.57 on Omarchy, AMD Radeon 680M.
- Already installed: gpu-screen-recorder, ffmpeg, qrencode, python3, node.

## Approaches
| Approach | Result |
|---|---|
| A. wayvnc + noVNC | not tried |
| B. H.264 through go2rtc | tried: 531 ms median delay on the Galaxy View (Chrome 50), too slow |
| C. Sunshine + Moonlight | rejected: needs an app on the device |
| D. Motion JPEG from wf-recorder, served by our own small server (used) | 160 ms median, works in old browsers without a tap; uses about 10 Mbit/s |

## Parts
1. Monitor: a Hyprland headless output, removed on exit.
2. Video: wf-recorder captures only that output as Motion JPEG.
3. Server: one page, one video stream, one touch endpoint, on port 8730.
4. Input: a Wayland virtual pointer bound to that output.

Security: the link carries a random one-time key and everything without it is refused.
Traffic is plain HTTP, so it is for trusted home Wi-Fi only, and the README says so.
