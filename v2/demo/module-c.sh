#!/bin/bash
# module-c.sh on|off : switch the intraday rule on the demo. The daily rule is not affected. Switched off, the EA closes the position the rule still holds.
case "$1" in on) v=true;; off) v=false;; *) echo "usage: module-c.sh on|off"; exit 1;; esac
sed -i "s/^InpNoise=.*/InpNoise=$v\r/" /mnt/data/.mt5demo/drive_c/MT5Demo/MQL5/Presets/ob2_demo.set
systemctl --user restart ob2-demo && echo "intraday rule $1"
