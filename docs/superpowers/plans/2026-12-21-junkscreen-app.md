# JunkScreen Android App Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Android app that finds the computer over Wi-Fi, pairs once, and is a full-screen touch monitor; USB optional.

**Architecture:** The running `junkscreen` command gains a TLS listener beside the web server, carrying length-prefixed messages: H.264 down, touches up. It announces itself with mDNS. The app discovers it, pins its certificate, and decodes to a TextureView.

**Tech Stack:** Python 3 standard library, `openssl`, `avahi-publish`, wf-recorder `h264_vaapi`; Java, Android SDK build-tools 35.0.0 with a shell script (no Gradle, no libraries).

**Spec:** `../../design-app.md`

## Global Constraints
- Port 8731/tcp; mDNS type `_junkscreen._tcp`; package `io.github.rustyisacat.junkscreen`; minSdk 21, targetSdk 35.
- Message: 1 byte type, 4 bytes big-endian length, payload. App to computer: `1` HELLO (JSON `{"token":s}` or `{"code":s}`), `2` TOUCH (JSON `{"t","x","y"}`), at most 4 KB. Computer to app: `1` OK (JSON `{"width":n,"height":n,"token":s?}`), `2` VIDEO (bytes), `3` NO (JSON `{"why":s}`).
- Nothing but NO is sent before a valid HELLO. HELLO must arrive within 10 s. At most 8 connections.
- Video: `wf-recorder -y -o junkscreen -c h264_vaapi -d /dev/dri/renderD128 -D -r 60 -b 0 -p g=60 -p b=8000000 -m h264 -f /dev/stdout`; a chunk is sent when the pipe has been quiet for 2 ms. A new viewer must start at a keyframe.
- Files in `~/.config/junkscreen/`: `cert.pem`, `key.pem` (0600), `devices.json` (0600, SHA-256 of each token).
- Five wrong codes turn pairing off until restart. `--forget` empties `devices.json`.
- The APK signing key is never in the repo.
- The browser version keeps working unchanged.

## Review Focus
1. Wi-Fi drops or the tablet sleeps mid-drag: button released, app reconnects by itself.
2. Computer restarts or gets a new address: the paired app finds it again with no code.
3. Certificate differs from the pinned one: the app refuses and says so; it never sends its token.
4. Slow Wi-Fi: delay must not build up; the connection is restarted at a keyframe instead.
5. Junk, huge lengths or half messages on port 8731: connection closed, nothing else affected.

## Files
`junk/pairing.py`, `junk/applink.py`, `junk/h264.py`; modify `junkscreen`, `junk/firewall.py`; `android/{AndroidManifest.xml,build.sh,src/io/github/rustyisacat/junkscreen/{Main,Link,Screen}.java}`; `tests/test_pairing.py`, `tests/test_applink.py`.

---

### Task 1: Pairing store and certificate

**Files:** Create: `junk/pairing.py`, `tests/test_pairing.py`

**Interfaces:** Produces: `Pairing(folder: Path, code: str)` with `check(hello: dict) -> tuple[bool, str | None]` (ok, new token), `forget() -> None`; `certificate(folder: Path) -> tuple[Path, Path]`.

- [ ] **Step 1:** Tests: right code returns a token that a fresh `Pairing` on the same folder accepts; wrong token refused; five wrong codes then the right one refused while stored tokens still work; `devices.json` and `key.pem` are mode 0600 and contain no plain token; `certificate` called twice returns the same file.
- [ ] **Step 2:** `python3 -m unittest -q tests.test_pairing` fails.
- [ ] **Step 3:** Implement; `secrets.token_urlsafe(32)`, `hmac.compare_digest`, `openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj /CN=junkscreen`.
- [ ] **Step 4:** Tests pass. **Step 5:** Commit `feat: app pairing`.

### Task 2: App listener, video chunks, command

**Files:** Create: `junk/h264.py`, `junk/applink.py`, `tests/test_applink.py`; Modify: `junkscreen`, `junk/firewall.py`

**Interfaces:**
- Consumes: `Pairing`, `certificate`, `pointer.Touch.handle`.
- Produces: `h264.chunks(fd, quiet=0.002) -> Iterator[bytes]`; `applink.serve(pairing, on_touch, record, host, port=8731, cert=None) -> server` with `shutdown()`; `firewall.help_text(net, ports: list[int], active)`.

- [ ] **Step 1:** Tests over loopback with a fake recorder: no HELLO, bad HELLO, length above 4 KB and half a message all end the connection without VIDEO; a good code gets OK then VIDEO in order; TOUCH reaches `on_touch`; disconnect stops the recorder and calls release; each connection starts its own recorder; a viewer that does not read for 2 s is dropped; `chunks` joins pieces written within the quiet time and splits across a longer gap; `help_text` lists both ports.
- [ ] **Step 2:** Tests fail.
- [ ] **Step 3:** Implement with `ssl.SSLContext`, one recorder per app connection (so every viewer starts at a keyframe), socket send timeout 2 s. In `junkscreen`: start the listener, run `avahi-publish -s <hostname> _junkscreen._tcp 8731` if present and kill it on exit, add `--usb` (`adb reverse tcp:8731 tcp:8731`, then `am start` the app with extra `usb=true`) and `--forget`.
- [ ] **Step 4:** All tests pass; start it, `avahi-browse -rt _junkscreen._tcp` shows it, Ctrl+C leaves no process behind.
- [ ] **Step 5:** Commit `feat: app listener`.

### Task 3: App, video and pairing

**Files:** Create: everything under `android/`

**Interfaces:**
- Consumes: the protocol above.
- Produces: `Link.connect(host, port, pinnedSha256OrNull, hello) -> Link` (`read()`, `send(type, bytes)`, `certSha256()`, `close()`); `Screen` (TextureView + MediaCodec, `feed(byte[])`, `release()`); `android/build.sh` writing `android/out/junkscreen.apk`.

- [ ] **Step 1:** `build.sh`: aapt2, `javac --release 8`, d8 `--min-api 21`, zipalign, apksigner with keystore from `$JUNKSCREEN_KEYSTORE` (default `~/.config/junkscreen/release.jks`, created if missing). `android/out/` is git-ignored.
- [ ] **Step 2:** `Main`: `NsdManager` discovery list, code entry, save host name, pin and token in `SharedPreferences`; compare the pin during the TLS handshake, before HELLO.
- [ ] **Step 3:** Build, `adb install -r`, verify on the View: listed, pairs with the code, picture full screen, median delay at most 120 ms by the flash method.
- [ ] **Step 4:** Commit `feat: android app`.

### Task 4: Touch, reconnect, USB

**Files:** Modify: `android/src/.../{Main,Screen,Link}.java`

- [ ] **Step 1:** One-finger touches as TOUCH messages with x,y in 0..1 of the picture, moves at most every 16 ms, resent every 500 ms while held; black bars ignored.
- [ ] **Step 2:** Reconnect every 2 s after any failure, restart decoder with it; keep screen on; `usb=true` connects to 127.0.0.1.
- [ ] **Step 3:** Verify on the View with `adb shell input`: tap and window drag land; kill and restart `junkscreen` and the app returns without a code; delete `cert.pem`, restart, and the app refuses; `junkscreen --usb` works with Wi-Fi off.
- [ ] **Step 4:** Commit `feat: app touch, reconnect and usb`.

### Task 5: Release and docs

**Files:** Modify: `README.md`, `docs/launch.md`, `CONTRIBUTING.md`, `install.sh`

- [ ] **Step 1:** README: app section (get APK from releases, pair, USB, `--forget`, both ports, first-pairing limit from the spec), measured delay in "Works on".
- [ ] **Step 2:** `install.sh` also names `openssl` and, as optional, `avahi`.
- [ ] **Step 3:** `python3 -m unittest -q` passes; `git ls-files | grep -E '\.(jks|pem|apk)$'` prints nothing.
- [ ] **Step 4:** Commit `docs: app`. Publishing waits for the user's say-so.
