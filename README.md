# JunkScreen

**Your junk drawer has a second monitor in it.**

![A window being dragged from a laptop screen onto the JunkScreen monitor](docs/demo.gif)

*Captured on Hyprland and a Galaxy View: the right side is the tablet's own screen. The taps were sent over USB (the white dots mark them), a script moves the window, the laptop side is a second virtual monitor and the device frames are drawn.*

Run one command, scan the QR code (or type a 6-digit code), and an old tablet or phone becomes a real extra
monitor with touch. Nothing to install on the device: it just needs a web browser.

```sh
curl -fsSL https://raw.githubusercontent.com/rustyisacat/junkscreen/main/install.sh | bash
junkscreen
```

Ctrl+C removes the monitor.

**Where it goes:** it starts to the right of your screen. `junkscreen --left` (or `--right`,
`--above`, `--below`) moves it, even while JunkScreen is running, and is remembered. That is
Hyprland only for now; elsewhere, move it in your display settings.

**Touch:** tap to click, drag to move things, and **tap with three fingers to close the window
under them** (Hyprland, Sway and Windows). It only ever closes windows on the JunkScreen monitor,
but it does not ask first.

On Hyprland the mouse pointer goes back where it was when you lift your finger, so your keyboard
and mouse stay on your computer. Elsewhere the pointer stays on the tablet's screen.

## Windows

Download this repo (Code → Download ZIP), unzip it somewhere you will keep it, and run once in that folder:

```bat
powershell -ExecutionPolicy Bypass -File windows\install.ps1
```

It asks for administrator rights and installs Python, ffmpeg, the open-source
[Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver), two tasks that
switch that screen on and off, and a firewall rule for devices on your own network. Then
double-click `windows\junkscreen.bat`. There is no QR code on Windows yet: type the address and code. `windows\uninstall.ps1` removes the driver, tasks and
rule (Python and ffmpeg stay). If you already use Virtual Display Driver, the installer stops and says
so; `install.ps1 -UseExistingDriver` shares it, and JunkScreen then switches that screen off when
it is not running.

Tested on **Windows 11 in a virtual machine**, with the app on a Galaxy View connected through
a USB cable: picture, taps and three-finger close. Not yet tried on a real PC or over Wi-Fi, and
video encoding on a graphics card (NVIDIA, Intel, AMD) is untested; the VM used the processor.
Windows does not let a normal program touch windows running as administrator, so taps on those
do nothing.

## Android app (Android 5.0 or newer)

Lower delay, full screen, and it finds your computer by itself. Get `junkscreen.apk` from
this repo's Releases page and install it, or build it with `android/build.sh` (needs the
Android SDK and a JDK).

1. Run `junkscreen` on the computer.
2. Open the app and tap your computer.
3. Type the 6-digit code. You only do this once.

No computer in the list? Tap "Type an address instead".

**Make the tablet a dedicated screen:** on the app's computer list, turn on "Start straight
into JunkScreen", press Home and pick JunkScreen (tap **Always** if asked). The tablet then boots into
your second monitor. To undo, press Back to reach the list and turn it off again.

**Over USB:** turn on USB debugging on the device, plug it in and run `junkscreen --usb`.
The app opens and connects by itself.

The app's connection is encrypted, and the app remembers your computer's identity from the
first pairing. Someone already tampering with your Wi-Fi at that first moment could pose as
your computer; later connections are protected. `junkscreen --forget` unpairs every device.
The app uses port 8731, so a firewall has to allow it too (`junkscreen` prints how).

## You need (Linux)

- Linux with **Hyprland** (Lua config, 0.55 or newer; tested on Omarchy, Hyprland 0.57) or
  **Sway** (tested on 1.12 in a headless session, not yet on a real Sway desktop).
- Or **GNOME** (tested on 51 in a container, not yet on a real desktop) or **KDE Plasma** (tested on
  6.8 in a container, not yet on a real desktop). Both need `python-gobject`, `gstreamer`,
  `gst-plugin-pipewire` and `gst-plugins-good`. For the app's video add `gst-plugin-va` (graphics
  chip) or `gst-plugins-ugly` (processor, works anywhere but uses more of it).
  Three-finger close does nothing on these two, because neither says which window is under your fingers.
- On KDE the first run asks you to allow screen sharing and remote control. GNOME asks nothing:
  JunkScreen uses GNOME's own screen interface, which a GNOME update could change.
- `qrencode` and `python3` everywhere, plus `wf-recorder` on Hyprland and Sway: `sudo pacman -S wf-recorder qrencode python`
- For the app: `openssl`, plus `avahi` so it can find your computer. The app's video also needs
  a graphics chip that can encode H.264 through VA-API (tested on AMD).
- **X11 desktops are not supported yet.**
- The device and computer on the same Wi-Fi. On a VPN and it picks the wrong address? Use `--host`.

## Page will not load?

`junkscreen` prints what lets your network in (commands for ufw and firewalld), like:

```sh
sudo ufw allow from 192.168.1.0/24 to any port 8730 proto tcp
```

## Use it on trusted home Wi-Fi only

Every run makes a new random key, carried by the QR link, and a 6-digit code for devices
without a camera (typing turns off after five wrong tries in the browser; the app has its own five). Once the code has been typed into a
browser, it no longer pairs the app until you restart, because it crossed the network unencrypted. The traffic
is plain HTTP, though: someone who can sniff your network could see the screen and the
key, and could then control the mouse. Do not use it on public or shared networks.

## Works on

| Device | Browser | Notes |
|---|---|---|
| Samsung Galaxy View (SM-T670, Android 5.1.1) | Chrome 50 | picture and touch; median delay 160 ms, 90% under 220 ms |
| Samsung Galaxy View | JunkScreen app | picture and touch; median delay 100 ms, 90% under 115 ms over Wi-Fi |

Only devices someone has actually tried are listed. Tried another? Open an issue with the
device, browser version and what happened.

## Limits

One finger (tap and drag), no sound, no keyboard. Delay is fine for chat, docs, music
and dashboards, not for games. The stream uses about 10 Mbit/s.
The monitor is 1920×1080; `--size 1280x720` is lighter for weak devices or slow Wi-Fi.

If you force-kill it (`kill -9`, or Task Manager on Windows), the extra monitor stays until the next run.

## License

[AGPL-3.0-or-later](LICENSE)
