"""Order block v2: scale-free detection, M1-accurate trade simulation, features known before the touch."""
import sys
import numpy as np, pandas as pd
from numba import njit
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TF = {"M15": 900, "H1": 3600, "H4": 14400, "D1": 86400}
# round-trip cost added on top of the M1 bar: (minimum spread, commission) in price units
_fx, _jpy = (0.00004, 0.000045), (0.006, 0.0065)
COST = {"XAUUSD": (0.12, 0.045), "XAGUSD": (0.02, 0.0009), "NAS100": (1.0, 0), "US500": (0.4, 0), "US30": (1.8, 0),
        "GER40": (1.2, 0), "BTCUSD": (20.0, 0), "EURUSD": (0.00002, 0.000045), "GBPUSD": _fx, "AUDUSD": _fx,
        "NZDUSD": (0.00006, 0.000045), "USDCAD": (0.00005, 0.00006), "USDCHF": (0.00005, 0.00004),
        "EURGBP": (0.00005, 0.000035), "USDJPY": (0.004, 0.0065), "EURJPY": _jpy, "GBPJPY": (0.012, 0.0065), "AUDJPY": (0.008, 0.0065)}
SYMS = list(COST)
PIV, MAXAGE, WARM = 3, 200, 520
TPS = np.array([0.5, 0.75, 1.0, 1.5, 2.0, 3.0])
SL_BUF, HOLD = 0.25, 100       # stop beyond the zone (ATR), time exit (bars)

FEATS = ["thick", "legatr", "legbars", "obbody", "fvg", "sweep", "bos", "volob", "volleg", "age", "excur", "mom3", "mom10",
         "mom30", "speed", "rsi", "ema50", "ema200", "slope200", "ret500", "pos100", "pos500", "atrr", "volr", "bodyprev",
         "wickprev", "hsin", "hcos", "dow", "nopp", "risk"]


def resample(d, sec):
    g = (d.time // sec) * sec
    r = d.groupby(g, sort=True).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                                    close=("close", "last"), vol=("tick_volume", "sum"), i0=("time", "size"))
    r["i1"] = r.i0.cumsum(); r["i0"] = r.i1 - r.i0
    return r


@njit(cache=True)
def ema(x, n):
    o = np.empty_like(x); o[0] = x[0]; a = 2 / (n + 1)
    for i in range(1, len(x)): o[i] = o[i-1] + a * (x[i] - o[i-1])
    return o


@njit(cache=True)
def wilder(x, n):
    o = np.empty_like(x); o[0] = x[0]
    for i in range(1, len(x)): o[i] = o[i-1] + (x[i] - o[i-1]) / n
    return o


@njit(cache=True)
def detect(o, h, l, c, atr):
    """Returns (confirm bar, OB bar, direction, zone lo, zone hi, leg extreme bar, broken level, swept level)."""
    n = len(c); out = []
    # last confirmed, not yet broken swing on each side, and the previous one (for the sweep test)
    lvl = np.full(2, np.nan); idx = np.full(2, -1); prv = np.full(2, np.nan)
    for t in range(2 * PIV, n):
        p = t - PIV
        ish = True; isl = True
        for k in range(1, PIV + 1):
            if h[p-k] > h[p] or h[p+k] >= h[p]: ish = False
            if l[p-k] < l[p] or l[p+k] <= l[p]: isl = False
        if ish: prv[0] = lvl[0] if idx[0] >= 0 else prv[0]; lvl[0] = h[p]; idx[0] = p
        if isl: prv[1] = lvl[1] if idx[1] >= 0 else prv[1]; lvl[1] = l[p]; idx[1] = p
        for s in (1, -1):
            a = 0 if s == 1 else 1; b = 1 - a
            if idx[a] < 0: continue
            if s * (c[t] - lvl[a]) <= 0: continue
            # origin of the leg = extreme since the broken swing
            e = idx[a]
            for k in range(idx[a], t + 1):
                if (s == 1 and l[k] < l[e]) or (s == -1 and h[k] > h[e]): e = k
            ob = -1
            for k in range(e, max(e - 6, 0), -1):
                if s * (c[k] - o[k]) < 0: ob = k; break
            broken = lvl[a]; idx[a] = -1
            if ob < 0: continue
            lo = l[ob]; hi = h[ob]
            if s == 1: lo = min(lo, l[e])
            else: hi = max(hi, h[e])
            if hi - lo < 0.05 * atr[t] or hi - lo > 3 * atr[t]: continue
            px = hi if s == 1 else lo
            if s * (c[t] - px) <= 0.1 * atr[t]: continue
            sw = lvl[b] if idx[b] >= 0 and idx[b] < e else prv[b]
            out.append((t, ob, s, lo, hi, e, broken, sw))
    return out


@njit(cache=True)
def sim(mo, mh, ml, mc, msp, i, iend, s, px, sl, tps, comm):
    """Trade filled during minute i. Pessimistic: stop first inside a minute, no target in the fill minute."""
    r = abs(px - sl); res = np.full(len(tps), np.nan); ex = np.full(len(tps), i)
    mfe = 0.0; left = len(tps)
    for k in range(i, iend):
        sp = 0.0 if s == 1 else msp[k]           # long exits on bid, short exits on ask
        adv = ml[k] if s == 1 else mh[k] + sp
        if s * (adv - sl) <= 0:
            op = mo[k] + sp
            f = sl if (k == i or s * (op - sl) > 0) else op
            for q in range(len(tps)):
                if np.isnan(res[q]): res[q] = (s * (f - px) - comm) / r; ex[q] = k
            return res, ex, mfe
        if k > i:
            fav = s * ((mh[k] if s == 1 else ml[k] + sp) - px) / r
            mfe = max(mfe, fav)
            for q in range(len(tps)):
                if np.isnan(res[q]) and fav >= tps[q]: res[q] = tps[q] - comm / r; ex[q] = k; left -= 1
            if left == 0: return res, ex, mfe
    k = iend - 1
    for q in range(len(tps)):
        if np.isnan(res[q]): res[q] = (s * (mc[k] + (0.0 if s == 1 else msp[k]) - px) - comm) / r; ex[q] = k
    return res, ex, mfe


@njit(cache=True)
def feats(j, t, ob, s, lo, hi, e, broken, sw, o, h, l, c, v, atr, atr100, e50, e200, rsi, vma, hour, dow, nopp):
    a = atr[j]; at = atr[t]; f = np.empty(31)
    px = hi if s == 1 else lo
    f[0] = (hi - lo) / a
    x = c[t]; mx = 0.0; vs = 0.0; best = px
    for k in range(e, t + 1):
        vs += v[k]
        if k >= 2:
            g = (l[k] - h[k-2]) if s == 1 else (l[k-2] - h[k])
            mx = max(mx, g)
    for k in range(t, j + 1): best = max(best, h[k]) if s == 1 else min(best, l[k])
    f[1] = s * (x - (lo if s == 1 else hi)) / at
    f[2] = t - e
    f[3] = abs(c[ob] - o[ob]) / max(h[ob] - l[ob], 1e-12)
    f[4] = mx / at
    f[5] = 0.0 if np.isnan(sw) else min(max(s * (sw - (lo if s == 1 else hi)) / at, -5.0), 5.0)
    f[6] = s * (x - broken) / at
    f[7] = v[ob] / vma[ob]
    f[8] = vs / (t - e + 1) / vma[t]
    f[9] = j - t
    f[10] = s * (best - px) / a
    f[11] = s * (c[j] - c[j-3]) / a
    f[12] = s * (c[j] - c[j-10]) / a
    f[13] = s * (c[j] - c[j-30]) / a
    f[14] = s * (c[j] - px) / a
    f[15] = s * (rsi[j] - 50)
    f[16] = s * (c[j] - e50[j]) / a
    f[17] = s * (c[j] - e200[j]) / a
    f[18] = s * (e200[j] - e200[j-20]) / a
    f[19] = s * (c[j] - c[j-500]) / a
    for q, w in ((20, 100), (21, 500)):
        mxh = h[j]; mnl = l[j]
        for k in range(j - w + 1, j + 1): mxh = max(mxh, h[k]); mnl = min(mnl, l[k])
        p = (px - mnl) / max(mxh - mnl, 1e-12)
        f[q] = p if s == 1 else 1 - p
    f[22] = a / atr100[j]
    f[23] = v[j] / vma[j]
    f[24] = s * (c[j] - o[j]) / a
    f[25] = ((min(o[j], c[j]) - l[j]) if s == 1 else (h[j] - max(o[j], c[j]))) / a
    f[26] = np.sin(2 * np.pi * hour / 24); f[27] = np.cos(2 * np.pi * hour / 24)
    f[28] = dow; f[29] = nopp
    f[30] = (hi - lo + SL_BUF * a) / a
    return f


def indicators(b):
    o, h, l, c = (b[k].to_numpy(float) for k in ("open", "high", "low", "close")); v = b.vol.to_numpy(float)
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h, pc) - np.minimum(l, pc)
    d = np.r_[0.0, np.diff(c)]
    up, dn = wilder(np.maximum(d, 0), 14), wilder(np.maximum(-d, 0), 14)
    return dict(o=o, h=h, l=l, c=c, v=v, atr=wilder(tr, 14), atr100=wilder(tr, 100), e50=ema(c, 50), e200=ema(c, 200),
                rsi=100 * up / np.maximum(up + dn, 1e-12), vma=np.maximum(ema(v, 50), 1.0))


def build(sym, tf, placebo=False, seed=0):
    d = pd.read_parquet(ROOT / f"data/m1/{sym}.parquet")
    d = d[d.time >= 1606780800].reset_index(drop=True)          # M1 is only dense from Dec 2020
    pt_guess = {"XAUUSD": .01, "XAGUSD": .001, "NAS100": .01, "US500": .01, "US30": .01, "GER40": .01, "BTCUSD": .01}.get(
        sym, .001 if "JPY" in sym else .00001)
    smin, comm = COST[sym]
    mt = d.time.to_numpy(); mo, mh, ml, mc = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    msp = np.maximum(d.spread.to_numpy() * pt_guess, smin)
    sec = TF[tf]; b = resample(d, sec); I = indicators(b)
    bt = b.index.to_numpy(); i0, i1 = b.i0.to_numpy(), b.i1.to_numpy(); n = len(b)
    obs = detect(I["o"], I["h"], I["l"], I["c"], I["atr"])
    rng = np.random.default_rng(seed); rows = []; conf = {1: [], -1: []}
    for t, ob, s, lo, hi, e, broken, sw in obs:
        conf[s].append(t)
        if t < WARM or t >= n - 2: continue
        if placebo:   # same zone geometry and distance, random bar and side
            a0 = I["atr"][t]; dist = s * (I["c"][t] - (hi if s == 1 else lo)) / a0; th = (hi - lo) / a0
            t = int(rng.integers(WARM, n - 2)); s = int(rng.choice([-1, 1])); a0 = I["atr"][t]
            p = I["c"][t] - s * dist * a0; lo, hi = (p - th * a0, p) if s == 1 else (p, p + th * a0)
        px = hi if s == 1 else lo
        a, z = i1[t], i1[min(t + MAXAGE, n - 1)]
        hit = (ml[a:z] + msp[a:z] <= px) if s == 1 else (mh[a:z] >= px)
        if not hit.any(): continue
        i = a + int(np.argmax(hit))
        jt = int(np.searchsorted(i1, i, side="right")); j = jt - 1      # last bar closed before the fill minute
        if j < t: continue
        sl = px - s * (hi - lo + SL_BUF * I["atr"][j])
        res, ex, mfe = sim(mo, mh, ml, mc, msp, i, min(i1[min(jt + HOLD, n - 1)], len(mt)), s, px, sl, TPS, comm)
        opp = conf[-s]; nopp = sum(1 for q in opp[-10:] if j - q < 50) if not placebo else 0
        hr = (mt[i] // 3600) % 24; dw = (mt[i] // 86400 + 3) % 7
        if placebo: ob = e = t; broken = sw = np.nan      # context features stay valid, zone-history ones do not
        f = feats(j, t, ob, s, lo, hi, e, broken, sw, I["o"], I["h"], I["l"], I["c"], I["v"], I["atr"], I["atr100"],
                        I["e50"], I["e200"], I["rsi"], I["vma"], hr, dw, nopp)
        rows.append((sym, tf, bt[t], bt[ob], mt[i], s, px, sl, *res, *mt[ex], mfe, *f))
    cols = ["sym", "tf", "t_conf", "t_ob", "t_fill", "dir", "entry", "sl"] + [f"r{x}" for x in TPS] + [f"x{x}" for x in TPS] + ["mfe"] + FEATS
    return pd.DataFrame(rows, columns=cols), len(obs), n


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    tf = sys.argv[1]; pl = len(sys.argv) > 2
    with ProcessPoolExecutor(int(__import__("os").environ.get("W","2"))) as ex:
        R = list(ex.map(build, SYMS, [tf] * len(SYMS), [pl] * len(SYMS)))
    D = pd.concat([r[0] for r in R]); D.to_parquet(ROOT / f"data/ds_{tf}{'_placebo' if pl else ''}.parquet")
    print(tf, "PLACEBO" if pl else "OB", "bars", sum(r[2] for r in R), "obs", sum(r[1] for r in R), "touched", len(D))
    print("  " + " | ".join(f"TP{x}: WR {(D[f'r{x}']>0).mean():.3f} E {D[f'r{x}'].mean():+.4f}R" for x in TPS))
