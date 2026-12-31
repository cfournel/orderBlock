#!/bin/bash
# Move the demo to a new account: switch.sh LOGIN [SERVER] , password on stdin. Best done when no position is open.
# The journal keeps every account. The password is used once, then only MT5's own encrypted store has it.
set -e; [ -n "$1" ] || { echo "usage: switch.sh LOGIN [SERVER] < password"; exit 1; }
L=$1; V=${2:-FusionMarkets-Demo}; IFS= read -r PW; C=/mnt/data/.mt5demo/drive_c; I=$C/ob2.ini; SET=$C/MT5Demo/MQL5/Presets/ob2_demo.set
systemctl --user stop ob2-demo
sed -i "s/^Login=.*/Login=$L\r/; s/^Server=.*/Server=$V\r/" "$I"; sed -i "s/^InpAccount=.*/InpAccount=$L\r/" "$SET"
cp -p "$I" "$I.keep"; trap 'mv -f "$I.keep" "$I"' EXIT
chmod 600 "$I"; { printf '[Common]\r\nPassword=%s\r\n' "$PW"; tail -n +2 "$I.keep"; } > "$I"
systemctl --user start ob2-demo; sleep 45
DISPLAY=:96 xdotool search --name "^$L" getwindowname || echo "not signed in: look at screen :96"
