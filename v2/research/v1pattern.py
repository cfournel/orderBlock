"""v1's own raw trigger (detectNewOB: one opposite candle, then two candles closing further) in the same simulator."""
import sys,numpy as np,pandas as pd,obgen
from numba import njit
@njit(cache=True)
def det(o,h,l,c,atr):
    out=[]
    for t in range(6,len(c)):
        for s in(1,-1):
            k=t-2
            if s*(c[k]-o[k])<0 and s*(c[k+1]-o[k+1])>0 and s*(c[t]-c[k+1])>0:
                px=h[k] if s==1 else l[k]
                if s*(c[t]-px)>0: out.append((t,k,s,l[k],h[k],k,px,np.nan))
    return out
obgen.detect=det
tf=sys.argv[1]
for pl in(False,True):
    D=pd.concat([obgen.build(s,tf,pl)[0] for s in sys.argv[2].split(',')])
    print(tf,sys.argv[2],'placebo' if pl else 'v1 OB  ',len(D),' | '.join(f"TP{x} WR {(D[f'r{x}']>0).mean():.3f} E {D[f'r{x}'].mean():+.3f}" for x in obgen.TPS))
