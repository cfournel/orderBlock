#!/bin/bash
# Demo terminal on its own virtual screen, in its own Wine prefix: nothing shared with the live terminal.
# Installed as /mnt/data/.mt5demo/start.sh, run by ob2-demo.service. The account is saved inside the terminal, no password here.
export WINEPREFIX=/mnt/data/.mt5demo WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" DISPLAY=:96
unset WAYLAND_DISPLAY
up() { pgrep -f 'MT5Demo.terminal64' >/dev/null; }
stop() { timeout 15 wine taskkill /IM terminal64.exe >/dev/null 2>&1; for _ in 1 2 3 4 5 6 7 8; do up || break; sleep 1; done; wineserver -k; kill $X; exit 0; }
trap stop TERM INT
# the config opens one fresh chart with one EA; drop charts kept from the last run
rm -f "$WINEPREFIX"/drive_c/MT5Demo/MQL5/Profiles/Charts/Default/*.chr
Xvfb :96 -screen 0 1280x800x24 >/dev/null 2>&1 & X=$!
sleep 1
wine 'C:\MT5Demo\terminal64.exe' /portable '/config:C:\ob2.ini' >/dev/null 2>&1 &
sleep 20 & wait $!
# a self-update restarts the terminal under another process: stay until it is really gone, then systemd starts it again
miss=0; while [ $miss -lt 3 ]; do sleep 10 & wait $!; up && miss=0 || miss=$((miss+1)); done
wineserver -k; kill $X; exit 1
