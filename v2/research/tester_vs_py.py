"""Per-year / per-symbol view of a tester CSV, and match against the Python signals."""
import sys,pandas as pd,numpy as np
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
T=pd.read_csv(sys.argv[1]); T['time']=pd.to_datetime(T.time)
i=T[T.entry==0].set_index('position'); o=T[T.entry==1].set_index('position')
J=i[['symbol','time','price','volume']].join(o[['time','price','profit','swap','commission','reason']],rsuffix='_x',how='inner')
J['comm']=J.commission+i.commission; J['net']=J.profit+J.swap+J.comm; J['y']=J.time.dt.year
f=lambda g:pd.Series(dict(n=len(g),WR=(g.net>0).mean(),net=g.net.sum(),PF=g.net[g.net>0].sum()/max(-g.net[g.net<0].sum(),1e-9),swap=g.swap.sum(),gross=g.profit.sum(),stops=(g.reason==4).sum()))
print(J.groupby('symbol').apply(f).round(2).to_string()); print(J.groupby('y').apply(f).round(2).to_string())
if len(sys.argv)>2:
    from ibs import run
    A=pd.concat([run(s,86400,stop=3,y1=2027) for s in J.symbol.unique()]); A['d']=pd.to_datetime(A.t,unit='s').dt.normalize(); A=A[(A.d>=J.time.min().normalize())&(A.d<=J.time.max())]
    k=set(zip(J.symbol,J.time.dt.normalize())); p=set(zip(A.s,A.d)); print('entries tester',len(k),'python',len(p),'common',len(k&p)); print('tester only',sorted((a,str(b)[:10]) for a,b in k-p)[:12]); print('python only',sorted((a,str(b)[:10]) for a,b in p-k)[:12])
