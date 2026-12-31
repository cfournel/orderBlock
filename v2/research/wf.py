"""Purged walk-forward: train on everything closed before the test year, score the year, report by score bucket.
2026 is the final holdout: it is only printed with --holdout."""
import sys, numpy as np, pandas as pd, lightgbm as lgb
from sklearn.metrics import roc_auc_score
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from obgen import FEATS, ROOT

P = dict(objective="binary", learning_rate=0.03, num_leaves=15, min_child_samples=200, feature_fraction=0.6,
         bagging_fraction=0.7, bagging_freq=1, lambda_l2=20, verbose=-1, num_threads=2, seed=7)


def load(tf):
    D = pd.read_parquet(ROOT / f"data/ds_{tf}.parquet").sort_values("t_fill").reset_index(drop=True)
    D["year"] = pd.to_datetime(D.t_fill, unit="s").dt.year
    return D


def walk(D, tp, years, rounds=250, mcs=200, feats=FEATS):
    out = []
    for y in years:
        t0 = pd.Timestamp(f"{y}-01-01").timestamp()
        tr = D[(D[f"x{tp}"] < t0 - 5 * 86400)]; te = D[D.year == y].copy()
        if len(te) == 0: continue
        m = lgb.train({**P, "min_child_samples": mcs}, lgb.Dataset(tr[feats], (tr[f"r{tp}"] > 0).astype(int)), rounds)
        te["p"] = m.predict(te[feats]); te["p0"] = (tr[f"r{tp}"] > 0).mean(); te["q"] = te.p.rank(pct=True)
        te["thr"] = np.searchsorted(np.sort(m.predict(tr[feats])), te.p) / len(tr)
        out.append(te)
    return pd.concat(out)


def report(tf, tp, O):
    r = O[f"r{tp}"]; s = f"{tf} TP{tp}: AUC {roc_auc_score(r > 0, O.p):.3f} all n={len(O)} WR {(r>0).mean():.3f} E {r.mean():+.3f}"
    for f in (0.8, 0.9, 0.95):
        k = O[O.q > f]; v = k[f"r{tp}"]
        s += f" | top{(1-f)*100:.0f}% n={len(k)} WR {(v>0).mean():.3f} E {v.mean():+.3f} t={v.mean()/v.std()*len(v)**.5:+.1f}"
    print(s, flush=True)
    print("    top10% E by year:", {int(y): round(g[g.q > .9][f"r{tp}"].mean(), 3) for y, g in O.groupby("year")}, flush=True)


if __name__ == "__main__":
    tf = sys.argv[1]; D = load(tf); mcs = {"D1": 40, "H4": 100}.get(tf, 200)
    years = [2026] if "--holdout" in sys.argv else [2022, 2023, 2024, 2025]
    for tp in (0.5, 1.0, 2.0): report(tf, tp, walk(D, tp, years, mcs=mcs, rounds={"D1": 80, "H4": 150}.get(tf, 250)))
