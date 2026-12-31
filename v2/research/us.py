"""Leads 68-72: dip entries on the four US indices with a high-win-rate exit, each against random days of the same uptrend with the same exit (200 draws)."""
import numpy as np,pandas as pd,leads2 as L
from obgen import ROOT
U=['US500','NAS100','US30','US2000']; rng=np.random.default_rng(2)
uni=lambda q:((q.ibs<.2)|(q.rsi<10)|q.lo7)&q.up
V={'68 US dip, out first close in profit':(L.dip,L.no,dict(win=True)),'69 US limit .5 ATR, out first profit':(lambda q:q.up,L.no,dict(win=True,limit=.5)),'70 US 2 votes of 3, out above 5-day avg':(lambda q:(L.v3(q)>=2)&q.up,lambda q:q.close>q.m5,{}),
'71 US any dip signal, out first profit':(uni,L.no,dict(win=True)),'72 US any dip signal, out IBS>.8':(uni,L.out,{})}
for n,(sg,ex,k) in V.items():
    T=L.A(U,sg,ex,**k); T.to_parquet(ROOT/f'data/lead_{n[:2]}.parquet'); T=T[T.t<1767225600]; y=T.t<1609459200
    p=np.mean([sg(L.D(s)).mean()/max(L.D(s).up.mean(),.01) for s in U]) if n[:2]!='69' else 1; rd=[]
    if p<1:
        for _ in range(60):
            R=L.A(U,lambda q:q.up&pd.Series(rng.random(len(q))<p,index=q.index),ex,**k); R=R[R.t<1767225600]; rd.append(((R.ret/R.risk).mean(),(R.ret>0).mean()))
    rd=np.array(rd) if rd else np.full((1,2),np.nan)
    print(f"{n:40s}| 17-20 {L.stat(T[y])} | 21-23 {L.stat(T[(T.t>=1609459200)&(T.t<1704067200)])} | 24-25 {L.stat(T[T.t>=1704067200])} | all {(T.ret/T.risk).mean():+.3f}R vs random {rd[:,0].mean():+.3f}R sd {rd[:,0].std():.3f} WR {rd[:,1].mean():.2f}",flush=True)
