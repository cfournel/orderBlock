"""Closed trades of the tester runs, split by period and market (profit + swap + commission)."""
import sys,pandas as pd
from pathlib import Path
R=Path(__file__).resolve().parent.parent/'results'
for n in sys.argv[1:]:
    d=pd.read_csv(R/f'{n}.csv'); d['net']=d.profit+d.swap+d.commission; g=d.groupby('position'); T=pd.DataFrame(dict(t=pd.to_datetime(g.time.max(),format='%Y.%m.%d %H:%M'),s=g.symbol.first(),net=g.net.sum(),swap=g.swap.sum(),n=g.size())); T=T[T.n>1]
    f=lambda q:f"n={len(q):4d} WR {(q.net>0).mean():.3f} PF {q.net[q.net>0].sum()/max(-q.net[q.net<0].sum(),.01):.2f} net {q.net.sum():+.0f} swap {q.swap.sum():.0f}"
    print(n,f(T))
    k=T.t.dt.year.astype(str) if T.t.dt.year.nunique()>1 else T.t.dt.month.map(lambda m:'jan-jul' if m<8 else 'aug-dec')
    for a,q in T.groupby(k): print('  ',a,f(q))
    for a,q in T.groupby('s'): print('  ',a,f(q))
