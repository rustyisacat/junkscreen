#!/bin/bash
# Throwaway: proves headless capture -> browser. Ctrl+C removes the extra monitor.
cd "$(dirname "$0")"
[ -s key ] || python3 -c 'import secrets;print(secrets.token_hex(3))' > key
export JS_KEY=$(<key)
hyprctl output remove junkscreen >/dev/null 2>&1
hyprctl eval 'hl.monitor({output="junkscreen", mode="1280x720@60", position="auto-right", scale=1})'
hyprctl output create headless junkscreen
trap 'kill $pid 2>/dev/null; hyprctl output remove junkscreen' EXIT
trap exit INT TERM HUP
ip=$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<NF;i++) if($i=="src") print $(i+1)}')
echo "open  http://$ip:8730/stream.html?src=screen   user: junk   password: $JS_KEY"
./go2rtc -config go2rtc.yaml & pid=$!
wait $pid
