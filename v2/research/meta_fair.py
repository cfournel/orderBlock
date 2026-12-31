"""Fair reading of meta_robust.py: every seed group against dropping the same number of trades at random, and against the rule with smaller positions at the same drawdown."""
import numpy as np,pandas as pd,meta as M
T=pd.read_parquet(M.F0).sort_values(['t','slot']).reset_index(drop=True); T['Y']=pd.to_datetime(T.t,unit='s').dt.year; te=T.Y>=2022; days=np.arange(T.t[te].min(),T.t[te].max()+1,86400)
S=pd.concat([pd.read_parquet(M.ROOT/f'data/meta_scores_{i}.parquet') for i in(0,6)],axis=1); S.columns=range(S.shape[1])
b=M.perf(T[te],1.,days); print('rule',np.round(b[:2],2)); print('rule at smaller size (factor, gain, drawdown):',[(f,*np.round(M.perf(T[te],f,days)[:2],1)) for f in(.6,.65,.7,.75,.8,.9)])
rng=np.random.default_rng(0); Y=T.Y[te].values
for q in(.2,.3,.4):
    A=np.array([M.perf(T[te],(S[c][te]>q).astype(float),days)[:2] for c in S]); e=S.mean(axis=1).groupby(T.Y).rank(pct=True); E=M.perf(T[te],(e[te]>q).astype(float),days)[:2]
    R=np.array([M.perf(T[te],(pd.Series(rng.random(te.sum())).groupby(Y).rank(pct=True).values>q).astype(float),days)[:2] for _ in range(400)])
    g,r=A[:,0],A[:,0]/A[:,1]; rr=R[:,0]/R[:,1]
    print(f'drop {q:.0%}: seeds mean {A.mean(0).round(1)} | 12 groups averaged {np.round(E,1)} | random mean {R.mean(0).round(1)} | random as good as: median seed gain {np.mean(R[:,0]>=np.median(g)):.2f} ratio {np.mean(rr>=np.median(r)):.2f}; averaged gain {np.mean(R[:,0]>=E[0]):.2f} ratio {np.mean(rr>=E[0]/E[1]):.2f}')
    print('   by year, averaged scores: mean bp of dropped trades',{y:round(1e4*T.ret[te&(T.Y==y)&(e<=q)].mean(),1) for y in range(2022,2027)},'all',{y:round(1e4*T.ret[te&(T.Y==y)].mean(),1) for y in range(2022,2027)})
