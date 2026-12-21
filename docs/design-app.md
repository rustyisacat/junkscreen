# JunkScreen stage 2: Android app

## Goal
Open the app and be a monitor: no address, no browser, full screen. Wi-Fi first, USB optional.
The browser version stays for everything that cannot install the app.

## What it does
- Lists computers running `junkscreen` on the Wi-Fi; tap one.
- First time only, type the 6-digit code. After that it connects by itself.
- Full screen, screen stays on, one-finger tap and drag.
- USB: `junkscreen --usb` sends the same connection over the cable (`adb reverse`)
  and opens the app. Needs USB debugging turned on.
- Android 5.0 or newer (the Galaxy View runs 5.1.1).

Not in this stage: sound, several devices at once, multi-finger gestures, Play Store.

## Video approaches
| Approach | Good | Bad |
|---|---|---|
| H.264 decoded by the tablet's video chip (pick, if the test passes) | Should be lower delay and far less Wi-Fi traffic | Unmeasured; old decoders can hold frames back |
| The same JPEG stream as the browser | Known: about 160 ms | About 10 Mbit/s; the app only adds convenience |
| Sunshine + Moonlight | Already good | It is someone else's app, not ours |

## First: the delay test
A throwaway app that only plays H.264 from this computer on the View, timed with the same
flashing method as before. It must beat the browser's 160 ms median (p90 218 ms).
If it does not, the app uses the JPEG stream and the rest of this design is unchanged.

## Computer side
- Announces itself with `avahi-publish`.
- A new port, 8731, for the app, with TLS. The certificate is made once; the app
  remembers it when pairing and refuses a different one later.
- Pairing with the code gives the app its own long-lived token, stored on the computer
  with owner-only permissions. `junkscreen --forget` removes all paired devices.
- Five wrong codes turn pairing off until restart.
- The firewall help prints the second port. Phone or tablet discovery may also need
  mDNS (UDP 5353) allowed; the test will show it.

Known limit: someone already tampering with the Wi-Fi at the moment of first pairing
could impersonate the computer. Later connections are protected.

## Release
An APK attached to the GitHub release, signed with a key that never enters the repo.

## Left to the builder
Screen layout, language (Java unless there is a reason), build tool, message format.

## Delay test result (Galaxy View, over Wi-Fi)
H.264 decoded by OMX.Exynos.avc.dec: median 97 ms, p90 116 ms, max 181 ms (30 flashes).
The browser version: median 160 ms, p90 218 ms. **H.264 passes; the app uses it.**
Recipe: wf-recorder h264_vaapi, 1280x720, 60 fps, no B-frames, raw h264; the computer
sends a chunk once the recorder has been quiet for 2 ms; MediaCodec draws to a TextureView.
