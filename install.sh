#!/usr/bin/env bash
# Installs into your home folder. Never uses sudo.
set -euo pipefail

main() { # nothing runs unless the whole script arrived through curl
  local repo=${JUNKSCREEN_REPO:-https://github.com/rustyisacat/junkscreen.git}
  local dir=${XDG_DATA_HOME:-$HOME/.local/share}/junkscreen
  local bin=$HOME/.local/bin
  local c missing=() needed=(python3 qrencode)

  command -v git >/dev/null || { echo "junkscreen needs git"; exit 1; }
  if [ -d "$dir/.git" ]; then git -C "$dir" pull -q --ff-only; else git clone -q --depth 1 "$repo" "$dir"; fi
  mkdir -p "$bin"
  ln -sfn "$dir/junkscreen" "$bin/junkscreen"
  echo "Installed $bin/junkscreen"

  case ":${XDG_CURRENT_DESKTOP:-}:" in
    *:GNOME:*|*:KDE:*) echo "GNOME and KDE also need the GStreamer packages listed under 'You need' in the README." ;;
    *)
      needed+=(wf-recorder)
      command -v hyprctl >/dev/null || command -v swaymsg >/dev/null || missing+=("Hyprland, Sway, GNOME or KDE") ;;
  esac
  for c in "${needed[@]}"; do command -v "$c" >/dev/null || missing+=("$c"); done
  [ ${#missing[@]} -eq 0 ] || echo "Still needed: ${missing[*]}"
  for c in openssl avahi-publish; do command -v "$c" >/dev/null || echo "For the Android app, also install: $c"; done
  case ":$PATH:" in *":$bin:"*) ;; *) echo "Add $bin to your PATH" ;; esac
}
main "$@"
