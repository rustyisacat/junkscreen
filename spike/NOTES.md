# Video path test

go2rtc v1.11.0 sha256 1929e3f41bbb9dae76e0180a25271f019c66e291aef316e225fd044fbb51686c
gpu-screen-recorder cannot capture a headless output (it only sees real displays).
wf-recorder 0.6.0 can; the working command is in go2rtc.yaml.
Verified on the computer: 1280x720 frame of the virtual monitor through go2rtc.
NOT yet measured: delay and readability on the Galaxy View.

## Galaxy View result (SM-T670, Android 5.1.1, Chrome 50)
- WebRTC offers only VP8/VP9, so H.264 over WebRTC fails there. MSE H.264 works.
- Video needs a tap to start; page script must be ES5.
- Picture is sharp at 1280x720. Player buffer reads about 120-400 ms; end-to-end delay not yet measured.

## Delay (30 flashes, tablet clock synced over devtools)
- H.264 MSE: median 531 ms, p90 662. Fails the 200 ms gate.
- VP8 WebRTC: go2rtc 1.11.0 rejects the track.
- Software MJPEG in an <img>: median 175 ms, p90 244, ~10 Mbit/s, no tap needed. Passes.
