"""Reality check on every lead kept on disk: weekly returns 2021-2025, t of each lead, and the best t that pure luck gives across all of them (weeks resampled together, 2000 draws)."""
import glob,re,numpy as np,pandas as pd
from obgen import ROOT
W={}
def add(n,T):
    T=T[(T.t>=1609459200)&(T.t<1767225600)]
    if len(T)>=30: r=T.ret/(T.risk if 'risk' in T else 1); W[n]=r.groupby(T.t//604800).sum()
for p in sorted(glob.glob(str(ROOT/'data/lead_*.parquet'))): add(re.search(r'lead_(\d+)',p)[1],pd.read_parquet(p))
i=24
for f in('ml2_3600_4','ml2_14400_6'):
    O=pd.read_parquet(ROOT/f'data/{f}.parquet')
    for M in(1,2,3): add(str(i),O[O.raw.abs()>M*O.cost]); i+=1
try:
    D=pd.read_parquet(ROOT/'data/trend_daily.parquet'); D.index=D.index.astype('datetime64[s]').astype('int64')
    for c in D:
        if c[:2].isdigit(): x=D[c]; x=x[(x.index>=1609459200)&(x.index<1767225600)]; W[c[:2]]=x.groupby(x.index//604800).sum()
except FileNotFoundError: pass
X=pd.DataFrame(W).reindex(range(1609459200//604800,1767225600//604800)).fillna(0); t=X.mean()/X.std()*len(X)**.5; Z=(X-X.mean()).to_numpy(); rng=np.random.default_rng(0); b=[]
for _ in range(2000): k=rng.integers(0,len(Z),len(Z)); z=Z[k]; b.append((z.mean(0)/z.std(0)*len(Z)**.5).max())
b=np.array(b); print(len(t),'leads with 30+ trades | best t from luck alone: median',round(np.median(b),2),'95 %',round(np.quantile(b,.95),2)); print(t.sort_values(ascending=False).head(10).round(2).to_dict()); print('p of the best, corrected:',round((b>=t.max()).mean(),3))
