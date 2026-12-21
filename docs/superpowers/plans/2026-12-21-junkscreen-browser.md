# JunkScreen (browser version) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One command makes any device with a web browser a real extra monitor, with touch.

**Architecture:** A Python command creates a Hyprland headless output, go2rtc runs gpu-screen-recorder on it on demand, and a small HTTP server on the LAN serves one page and proxies the video handshake to go2rtc. Touches come back over HTTP and go to a Wayland virtual pointer bound to that output.

**Tech Stack:** Python 3 standard library only, Hyprland 0.57 (Lua config), gpu-screen-recorder 6.2, go2rtc v1.11.0, qrencode, pytest.

**Spec:** `../../../design.md`

## Global Constraints
- Name: `JunkScreen`; command `junkscreen`; output name `junkscreen`.
- Runtime dependencies: python3, gpu-screen-recorder, qrencode, go2rtc v1.11.0 (downloaded to `~/.local/share/junkscreen/go2rtc`, SHA-256 pinned in code). No pip packages.
- Ports: page 8730/tcp on LAN; media 8555/tcp+udp on LAN; go2rtc API 127.0.0.1:1984; go2rtc RTSP off.
- Every HTTP request needs `?k=<key>` (`secrets.token_urlsafe(16)`, new each run), else 403.
- Nothing installed on the device. Page script must run on Android 7 Chrome: ES2017, no optional chaining.
- Default 1280x720@60, 8000 kbps H.264; `--size WxH` overrides.
- Scripts never run sudo. Never edit the user's Hyprland config files.

## Review Focus
1. Firewall (ufw is active here) blocks the device: print the exact allow commands.
2. Ctrl+C, closed terminal, kill or crash: no ghost monitor remains.
3. Second copy started: it refuses and leaves the first one's monitor alone.
4. Device shape differs from 16:9 or is rotated: touches still land under the finger; touches on black bars are ignored.
5. Device sleeps or leaves mid-drag: the mouse button is released.

## Files
`junkscreen` (entry script), `js/monitor.py`, `js/video.py`, `js/server.py`, `js/pointer.py`, `js/page.html`, `tests/`, `README.md`.

---

### Task 1: Prove the video path (gate)

**Files:** Create: `spike/run.sh`, `spike/go2rtc.yaml`, `spike/NOTES.md`, `.gitignore` (`spike/go2rtc`, `__pycache__/`)

**Interfaces:** Produces: the working capture command line, recorded in `spike/NOTES.md`.

- [ ] **Step 1:** `git init`; download go2rtc v1.11.0 `go2rtc_linux_amd64` into `spike/`; record its `sha256sum` in `NOTES.md`.
- [ ] **Step 2:** `run.sh` runs `hyprctl eval 'hl.monitor({output="junkscreen", mode="1280x720@60", position="auto-right", scale=1})'`, then `hyprctl output create headless junkscreen`, traps EXIT with `hyprctl output remove junkscreen`, then starts go2rtc with this stream:
  `screen: exec:gpu-screen-recorder -w junkscreen -c flv -k h264 -bm cbr -q 8000 -f 60 -keyint 1 -tune performance -cursor yes -o /dev/stdout`
  For this throwaway test only, go2rtc's page listens on the LAN.
- [ ] **Step 3:** Verify: `hyprctl monitors` lists `junkscreen` at 1280x720, and `http://127.0.0.1:1984/stream.html?src=screen` shows it.
- [ ] **Step 4:** The user opens the LAN address on the Galaxy View (after opening the firewall). Film a millisecond clock on both screens; note the difference in `NOTES.md`.
- [ ] **Step 5:** Gate: at most 200 ms and readable text means continue. Otherwise stop and report.
- [ ] **Step 6:** Commit `spike: prove headless capture to browser`.

### Task 2: Monitor lifecycle

**Files:** Create: `js/monitor.py`, `tests/test_monitor.py`

**Interfaces:** Produces: `create(width:int, height:int, run=subprocess.run) -> None`, `remove(run=subprocess.run) -> None`, `lock(path:Path) -> IO` (raises `AlreadyRunning`), `parse_size(s:str) -> tuple[int,int]`.

- [ ] **Step 1:** Tests: `parse_size("1920x1200") == (1920,1200)`; `"0x0"`, `"abc"`, `"1281x720"` raise `ValueError` (even numbers, 320..3840). A fake `run` records that `create` removes a stale `junkscreen` first, then evals the monitor rule, then creates the output; a `hyprctl` reply other than `ok` raises `RuntimeError`. A second `lock` on the same path raises `AlreadyRunning`.
- [ ] **Step 2:** `pytest tests/test_monitor.py` fails.
- [ ] **Step 3:** Implement with `fcntl.flock`; commands as in Task 1.
- [ ] **Step 4:** Tests pass. **Step 5:** Commit `feat: monitor lifecycle`.

### Task 3: Video, server and command

**Files:** Create: `js/video.py`, `js/server.py`, `js/page.html`, `junkscreen`, `tests/test_server.py`

**Interfaces:**
- Consumes: Task 2 functions.
- Produces: `video.ensure_go2rtc() -> Path`, `video.config(width,height) -> str`, `video.start(binary, cfg) -> subprocess.Popen`; `server.make(key:str, on_touch:Callable[[dict],None], upstream:str, host="0.0.0.0", port=8730) -> ThreadingHTTPServer`.
- Routes: `GET /`, `POST /offer` (SDP to `upstream/api/webrtc?src=screen`), `GET /mjpeg` (from `upstream/api/stream.mjpeg?src=screen_mjpeg`), `POST /touch`.

- [ ] **Step 1:** Tests against a fake upstream: every route without the key or with a wrong one returns 403; `/offer` returns the upstream answer; `/api/streams` returns 404; a body over 64 KB returns 413; bad JSON on `/touch` returns 400. `config()` output contains `listen: "127.0.0.1:1984"`, RTSP `listen: ""`, webrtc `listen: ":8555"`, streams `screen` and `screen_mjpeg: ffmpeg:screen#video=mjpeg`.
- [ ] **Step 2:** Tests fail.
- [ ] **Step 3:** Implement. Page: full-screen `<video autoplay muted playsinline>` with `object-fit: contain`, `RTCPeerConnection` receive-only, send offer after ICE gathering, switch to an `<img src="/mjpeg">` if no frame in 5 s, reconnect on failure. The entry script locks, creates the monitor, starts go2rtc and the server, prints `qrencode -t ANSIUTF8` of `http://<lan-ip>:8730/?k=<key>`, and if `systemctl is-active ufw` says active prints `sudo ufw allow from <subnet> to any port 8730 proto tcp` and `sudo ufw allow from <subnet> to any port 8555`. SIGINT, SIGTERM, SIGHUP and exceptions all reach one `finally` that stops go2rtc and removes the monitor.
- [ ] **Step 4:** Tests pass. Manually: start, Ctrl+C, close the terminal, start a second copy; `hyprctl monitors` shows no leftover and the second copy exits with "already running".
- [ ] **Step 5:** Commit `feat: junkscreen command and browser page`.

### Task 4: Touch

**Files:** Create: `js/pointer.py`, `tests/test_pointer.py`; Modify: `js/page.html`, `junkscreen`

**Interfaces:**
- Consumes: `server.make(..., on_touch=...)`.
- Produces: `Pointer(output_name)` with `move(x:float, y:float)`, `down()`, `up()`, `close()`; `Touch(pointer, timeout=1.5, clock=time.monotonic)` with `handle(msg:dict)` and `tick()`. Messages: `{"t":"down"|"move"|"up","x":0..1,"y":0..1}`.

- [ ] **Step 1:** Tests with a fake pointer: `down` moves then presses; x or y outside 0..1, or not a number, is ignored; `up` without `down` does nothing; a held button with no message for 1.5 s is released by `tick()`; `close` releases it.
- [ ] **Step 2:** Tests fail.
- [ ] **Step 3:** Implement `Pointer` by speaking the Wayland wire protocol over `$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY`: bind `wl_seat`, `wl_output` v4 (match by name) and `zwlr_virtual_pointer_manager_v1` v2, `create_virtual_pointer_with_output`, then `motion_absolute` with extent 65535, `button` 0x110, `frame`.
- [ ] **Step 4:** Page: map pointer events to 0..1 within the visible video rectangle (excluding black bars), ignore extra fingers, send at most one `move` per 33 ms, resend while held every 500 ms.
- [ ] **Step 5:** Tests pass. Manually: `move(0.5,0.5)` then `hyprctl cursorpos` is the middle of `junkscreen`. On the Galaxy View, tap corners and drag a window, upright and rotated.
- [ ] **Step 6:** Commit `feat: touch input`.

### Task 5: README, clean repo and launch kit

**Files:** Create: `README.md`, `LICENSE` (MIT), `install.sh`, `docs/launch.md`, `docs/demo.gif`, `CONTRIBUTING.md`; Delete: `spike/`

- [ ] **Step 1:** README first screen: one-line pitch, demo GIF slot, requirements, the one command, firewall lines, "trusted home Wi-Fi only".
- [ ] **Step 2:** Follow the README from a fresh clone; it works.
- [ ] **Step 3:** `git ls-files | xargs grep -nE '192\.168\.|/home/|@gmail'` prints nothing.
- [ ] **Step 4:** `install.sh`: a one-line install that needs no sudo and prints any missing dependency.
- [ ] **Step 5:** `docs/demo.gif`, under 10 MB, at the top of the README: the user films the tablet waking up as a monitor and a window being dragged onto it; trim with ffmpeg.
- [ ] **Step 6:** README hook `Your junk drawer has a second monitor in it.`, then a "works on" table listing only devices actually tested, and how to report a new one. `CONTRIBUTING.md` lists starter tasks: other Linux desktops, Android app, OS images.
- [ ] **Step 7:** `docs/launch.md`: draft posts for r/unixporn, r/hyprland, r/linux and Show HN, plus GitHub description and topics. The user posts them; no bought or traded stars.
- [ ] **Step 8:** Commit `docs: README and launch kit`. Publishing to GitHub waits for the user's say-so.
