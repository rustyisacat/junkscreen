#!/usr/bin/env bash
# Installs into your home folder. Never uses sudo.
set -euo pipefail

repo=${JUNKSCREEN_REPO:-https://github.com/rustyisacat/junkscreen.git}
dir=${XDG_DATA_HOME:-$HOME/.local/share}/junkscreen
bin=$HOME/.local/bin

command -v git >/dev/null || { echo "junkscreen needs git"; exit 1; }
if [ -d "$dir/.git" ]; then git -C "$dir" pull -q --ff-only; else git clone -q --depth 1 "$repo" "$dir"; fi
mkdir -p "$bin"
ln -sfn "$dir/junkscreen" "$bin/junkscreen"
echo "Installed $bin/junkscreen"

missing=()
for c in python3 wf-recorder qrencode; do command -v "$c" >/dev/null || missing+=("$c"); done
command -v hyprctl >/dev/null || command -v swaymsg >/dev/null || missing+=("hyprland or sway")
[ ${#missing[@]} -eq 0 ] || echo "Still needed: ${missing[*]}"
for c in openssl avahi-publish; do command -v "$c" >/dev/null || echo "For the Android app, also install: $c"; done
case ":$PATH:" in *":$bin:"*) ;; *) echo "Add $bin to your PATH" ;; esac
