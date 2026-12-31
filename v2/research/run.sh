#!/bin/bash
# Run a research script inside a hard memory cap (default 4 GB, no swap) at low priority, so the desktop stays usable.
exec systemd-run --user --scope --quiet -p MemoryMax="${MEM:-4G}" -p MemorySwapMax=0 -p CPUWeight=20 nice -n 15 ionice -c3 "$(dirname "$0")/../.venv/bin/python" -W ignore "$@"
