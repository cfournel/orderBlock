"""IBS dip-buying on indices, checked on bars rebuilt from M1 (2021-2025 only, 2026 stays closed)."""
import numpy as np,pandas as pd
from obgen import COST,resample,indicators,detect,ROOT
IDX=['US500','NAS100','GER40','US30']; PT=.01
def bars(s,tf,y1=2026):
    d=pd.read_parquet(ROOT/f'data/m1/{s}.parquet'); d=d[(d.time>=1606780800)&(d.time<pd.Timestamp(f'{y1}-01-01').timestamp())].reset_index(drop=True)
    return d,resample(d,tf)
def trend(s,t):   # SMA200 of the previous daily closes, from the long daily history
    q=pd.read_parquet(ROOT/f'data/m1/{s}_D1.parquet'); c=q.close; up=(c>c.rolling(200).mean())
    i=np.searchsorted(q.time.to_numpy()+86400,t,side='right')-1; return up.to_numpy()[i]
def zones(b):
    I=indicators(b); return I,detect(I['o'],I['h'],I['l'],I['c'],I['atr'])
def run(s,tf,lo=.2,hi=.8,sma=True,maxb=10,ob=None,stop=None,y1=2026):
    d,b=bars(s,tf,y1); o,h,l,c=(b[k].to_numpy(float) for k in('open','high','low','close')); t=b.index.to_numpy(); n=len(b)
    I,Z=zones(b); a=I['atr']; ibs=(c-l)/np.maximum(h-l,1e-9); up=trend(s,t+tf) if sma else np.ones(n,bool)
    near=np.zeros(n,bool)     # bar traded into a live bullish order block of the same timeframe
    for z in Z:
        if z[2]!=1: continue
        for k in range(z[0]+1,min(z[0]+200,n)):
            if l[k]<=z[4]: near[k]=True
            if c[k]<z[3]: break
    out=[]; i=60; cost=COST[s][0]+COST[s][1]
    while i<n-2:
        ok=ibs[i]<lo and up[i] and (h[i]-l[i])>0 and (ob is None or near[i]==ob)
        if not ok: i+=1; continue
        e=i+1; j=e; px=o[e]+cost; sl=px-stop*a[i] if stop else -1; xp=None
        while True:
            if l[j]<=sl: xp=min(sl,o[j]) if j>e else sl; tx=t[j]; break
            if ibs[j]>hi or j-e>=maxb or j>=n-2: xp=o[j+1]; tx=t[j+1]; break
            j+=1
        nights=tx//86400-t[e]//86400
        out.append((s,t[e],xp/px-1-.0002*nights,nights,(l[e:j+1].min()-px)/a[i],a[i]/px)); i=max(j,i+1)
    return pd.DataFrame(out,columns=['s','t','ret','nights','mae','atr'])
def show(nm,T):
    r=T.ret; k=T.groupby(T.t//86400).ret.sum(); w=T.groupby(T.t//(7*86400)).ret.sum()
    print(f"{nm:34s} n={len(r):5d} WR {(r>0).mean():.3f} avg {r.mean()*100:+.3f}% PF {r[r>0].sum()/-r[r<0].sum():.2f} t(week-clustered)={w.mean()/w.std()*len(w)**.5:+.1f} mae5% {T.mae.quantile(.05):.1f}ATR yr",(r.groupby(pd.to_datetime(T.t,unit='s').dt.year).sum()*100).round(1).to_dict(),flush=True)
if __name__=='__main__':
    R=lambda *a,**k: pd.concat([run(s,*a,**k) for s in IDX])
    for nm,tf in(('D1',86400),('H4',14400),('H1',3600)):
        show(nm+' IBS trend',R(tf)); show(nm+' IBS no trend',R(tf,sma=False))
        show(nm+' IBS trend, in OB',R(tf,ob=True)); show(nm+' IBS trend, NOT in OB',R(tf,ob=False))
    for st in(1.5,2,3,4): show(f'D1 IBS trend stop {st} ATR',R(86400,stop=st))
    for s in IDX: show('D1 '+s,run(s,86400))
