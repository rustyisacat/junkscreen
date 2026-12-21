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
| Approach | Good | Bad |
|---|---|---|
| A. wayvnc + noVNC | Least code, very old browsers work | Choppy for moving windows |
| B. Hardware H.264 sent to the browser with go2rtc (pick) | Smooth, falls back to other formats for weak browsers, no install on device | We write the glue and the touch path, one extra download |
| C. Sunshine + Moonlight | Best video | Needs an app on the device, so it is not "any browser" |

B is the pick (Claude's call): it is the only one that is both smooth and browser-only.

## Parts
1. **Monitor:** create a Hyprland headless output sized to the device, remove it on exit.
2. **Video:** capture only that output, encode on the GPU, hand it to go2rtc.
3. **Page:** full-screen video, sends touches back.
4. **Input:** turns touches into pointer events on that output only.
5. **Command:** starts all of it, prints the QR code.

Security: the QR link carries a random one-time key, and our server refuses anything
without it. go2rtc's control page listens on this computer only. Its video port (8555) is
open to the Wi-Fi, but the video is encrypted and only starts after a keyed handshake.
It is for trusted home Wi-Fi, and the README says so.

## First thing to prove (before the rest)
Capture a headless output and play it on the Galaxy View. If capture fails or delay is
unusable, stop and revisit the approach. No latency figure has been measured yet.

## Left to the builder
Language of the glue, page layout, default resolution and bitrate, how input is injected.
