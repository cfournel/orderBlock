"""Read MetaTrader 5 .hcc files (M1 history, one file per symbol and year) without a terminal."""
import struct, sys, os
from pathlib import Path
import numpy as np, pandas as pd

HIST = Path(os.environ.get("MT5_HIST", "/mnt/data/.mt5/drive_c/Program Files/MetaTrader 5/Bases/FusionMarkets-Live/history"))
RATE = np.dtype([("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"),
                 ("tick_volume", "<i8"), ("spread", "<i4"), ("real_volume", "<i8")])
IDX0, IDXSZ, BLK_HDR = 0xE4, 18, 129


def read_hcc(path, daily=False):
    b = Path(path).read_bytes()
    first = struct.unpack_from("<I", b, IDX0 + 14)[0]
    out = []
    for p in range(IDX0, min(first - IDXSZ + 1, IDX0 + 828 * IDXSZ), IDXSZ):   # the table has 828 slots; what follows can be stale data, and read as slots it fills the RAM
        n, off = struct.unpack_from("<H", b, p + 2)[0], struct.unpack_from("<I", b, p + 14)[0]
        if n == 0 or off == 0 or off + BLK_HDR + n * RATE.itemsize > len(b):
            continue
        r = np.frombuffer(b, RATE, n, off + BLK_HDR)
        # The first record of every block is the DAILY bar of that day stamped 00:00, not a minute.
        # Keeping it would leak the whole day's range into the 00:00 minute.
        out.append(r[:1] if daily else r[1:])
    return np.concatenate(out) if out else np.empty(0, RATE)


def load_symbol(sym, daily=False):
    a = np.concatenate([read_hcc(p, daily) for p in sorted((HIST / sym).glob("*.hcc"))])
    d = pd.DataFrame({k: a[k].astype(a[k].dtype.newbyteorder("=")) for k in RATE.names if k != "real_volume"})
    ok = (d.high >= d[["open", "close"]].max(axis=1)) & (d.low <= d[["open", "close"]].min(axis=1)) & (d.low > 0) & d.time.between(8e8, 1.8e9) & (d.close < 1e7) & (d.time % 60 == 0)
    bad = int((~ok).sum())
    d = d[ok].drop_duplicates("time").sort_values("time").reset_index(drop=True)
    return d, bad


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
    for s in sys.argv[2:] or sorted(p.name for p in HIST.iterdir()):
        d, bad = load_symbol(s)
        d.to_parquet(out / f"{s}.parquet")
        load_symbol(s, True)[0].to_parquet(out / f"{s}_D1.parquet")
        t = pd.to_datetime(d.time, unit="s")
        print(s, len(d), "bad", bad, t.iloc[0], t.iloc[-1], d.close.iloc[-1], "spread med", d.spread.median(),
              t.dt.year.value_counts().sort_index().tail(8).to_dict())
